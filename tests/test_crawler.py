import io
import json
import os
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import httpx
from bs4 import BeautifulSoup

from crawler.__main__ import collect, enrich_details
from crawler.fetch import Reader
from crawler.listing import CITIES, Listing, clean_areas, features
from crawler.notify import digest, notify
from crawler.sources import hbhousing, housefun, moi, sale591
from crawler.store import export_sqlite, merge


def offer(source="a", sn="1", price=1500, stamp="t1", floor="3/10"):
    return Listing(source, sn, "https://example.org/" + sn, "台北市中山區民生東路一段５號",
                   price, "28.6", "3房2廳1衛", floor, lat=25.05526, lon=121.5261).public(CITIES[0], stamp)


class HistoryTest(unittest.TestCase):
    def test_first_run_then_price_change_and_new_cross_site_pair(self):
        records = {}
        first = merge([offer(), offer("b", price=1510)], records, set())
        self.assertEqual(len(first), 1)
        self.assertEqual(digest(first), "")
        self.assertEqual(first[0]["offers"][0]["address"], "臺北市中山區民生東路一段")
        baseline = {("a", CITIES[0]), ("b", CITIES[0])}
        second = merge([offer(price=1350, stamp="t2"), offer("a", "2", floor="4/10"),
                        offer("b", "5", floor="4/10")], records, baseline)
        self.assertEqual(len(second), 2)
        self.assertEqual(second[0]["offers"][0]["changes"], [["t1", 1500], ["t2", 1350]])
        self.assertIn("新發現 1 組", digest(second))
        self.assertEqual(digest(merge([offer("b", "5", stamp="t3", floor="4/10")], records, baseline)), "")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "history.sqlite"
            export_sqlite(records, path)
            db = sqlite3.connect(path)
            self.assertEqual(db.execute("SELECT count(*) FROM prices").fetchone()[0], 6)
            db.close()

    def test_missing_floor_and_different_prices_are_not_merged(self):
        self.assertEqual(len(merge([offer(), offer("b", floor=""), offer("c", price=1800)], {}, set())), 3)

    def test_notifications_are_independent_and_skip_first_run(self):
        with patch.dict(os.environ, dict(LINE_CHANNEL_ACCESS_TOKEN="test", LINE_TO="to",
                                         SMTP_HOST="host", SMTP_PASSWORD="pw", SMTP_USER="user",
                                         EMAIL_TO="to"), clear=True), \
                patch("crawler.notify.line", side_effect=TimeoutError) as line, \
                patch("crawler.notify.email") as email:
            notify(merge([offer()], {}, set()))
            line.assert_not_called()
            email.assert_not_called()
            with self.assertRaises(SystemExit):
                notify(merge([offer()], {}, {("a", CITIES[0])}))
            email.assert_called_once()


class AreaTest(unittest.TestCase):
    def test_housefun_breakdown_does_not_replace_listed_area_or_include_land(self):
        soup = BeautifulSoup("""
            <link rel="canonical" href="https://buy.housefun.com.tw/buy/house/42">
            <ul><!-- 坪數資訊 --><li><div><p>坪數資訊</p></div><ul>
              <li>建物坪數：92.21 坪</li><li>7樓建物：32.06 坪</li>
              <li>附屬建物：12.16 坪<ul>
                <li>陽臺：<span>2.39</span> 坪</li><li>露台：9.77 坪</li>
              </ul></li>
              <li>共用坪數：6.62 坪</li><li>頂樓增建：41.37 坪</li>
            </ul><ul><li>土地坪數：45 坪</li><li>廣告文字：99 坪</li></ul></li></ul>
        """, "html.parser")
        self.assertFalse(housefun.parse_areas(soup, "43"))
        row = Listing(housefun.NAME, "42", housefun.BASE + "/buy/house/42", "臺北市信義區",
                      5084, 50.84, area_details=housefun.parse_areas(soup, "42")).public(CITIES[0], "t1")
        self.assertEqual((row["area"], row["unit"]), (50.84, 100))
        self.assertNotIn("area_details", row)
        self.assertEqual(row["areaDetails"], {
            "建物面積": 92.21, "7樓建物": 32.06, "附屬建物": 12.16,
            "陽台": 2.39, "露台": 9.77, "公設": 6.62, "頂樓增建": 41.37,
        })

    def test_hbhousing_nested_areas_and_rooftop_layout_are_not_added_up(self):
        data = [
            {"sn": 1, "area": 2, "mainArea": 3, "affiliatedArea": 4, "publicFacilityArea": 5,
             "parkingArea": 6, "basementArea": 7, "affiliatedDetails": 8, "rooftopAddition": 9,
             "style": 16, "elevator_YN": 17, "parking_YN": 18},
            "ZS1", 64.63, 33.95, 5.36, 18.95, 6.36, 0, [10, 13], "1房(室)/1廳/1衛",
            {"name": 11, "area": 12}, "陽台", 3.46, {"name": 14, "area": 15}, "雨遮", 1.9,
            "透天", "1", "0",
        ]

        def soup():
            return BeautifulSoup(f'<script id="__NUXT_DATA__">{json.dumps(data)}</script>', "html.parser")

        def parts(sn):
            return clean_areas(hbhousing.parse_areas(soup(), sn))

        self.assertFalse(parts("ZS2"))
        self.assertFalse(hbhousing.parse_details(soup(), "ZS2"))
        self.assertEqual(parts("ZS1"), {
            "建物面積": 64.63, "主建物": 33.95, "附屬建物": 5.36, "陽台": 3.46,
            "雨遮": 1.9, "公設": 18.95, "車位": 6.36, "加蓋": None,
        })
        found = hbhousing.parse_details(soup(), "ZS1")
        self.assertEqual(features(found["kind"], found["elevator"], found["parking"]),
                         {"kind": "透天", "elevator": True, "parking": False})
        data[9] = "12.34 坪"
        self.assertEqual(parts("ZS1")["頂樓增建"], 12.34)

    def test_building_type_labels_and_elevator_inference(self):
        def row(kind, **flags):
            return Listing("a", "1", "https://example.org/1", "臺北市中正區重慶南路", 1000, 20,
                           kind=kind, **flags).public(CITIES[0], "t1")

        self.assertEqual({k: row("大樓", parking=False)[k] for k in ("kind", "elevator", "parking")},
                         {"kind": "電梯大樓", "elevator": True, "parking": False})
        self.assertIs(row("公寓")["elevator"], False)
        self.assertIs(row("公寓", elevator=True)["elevator"], True)
        self.assertIsNone(row("透天厝")["elevator"])
        self.assertEqual((row("車位")["kind"], row("車位")["parking"]), ("車位", True))
        self.assertEqual((row("景秀華廈")["kind"], row("景秀華廈")["elevator"]), (None, None))
        soup = BeautifulSoup("""
            <link rel="canonical" href="https://buy.housefun.com.tw/buy/house/42">
            <script>var ltm_data = {"pagedata": {"id": "42", "house_data":
              {"type": "公寓", "parking_space": ""}}};</script>
            <ul><li><p>基本資訊</p><ul><li>景秀華廈</li><li>公寓</li><li>1部電梯</li></ul></li>
            <li><p>車位資訊</p><ul><li>坡道平面固定車位</li></ul></li></ul>
        """, "html.parser")
        found = housefun.parse_details(soup, "42")
        self.assertEqual((found["kind"], found["elevator"], found["parking"]), ("公寓", True, True))
        self.assertFalse(housefun.parse_details(soup, "43"))

    def test_detail_cache_is_per_offer_and_denial_keeps_listings(self):
        paths = []

        def page(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            paths.append(request.url.path)
            if request.url.path == "/1":
                return httpx.Response(200, text="<li><p>坪數資訊</p><ul><li>主＋陽：9.790001 坪</li></ul></li>")
            return httpx.Response(403)

        today = "2026-01-02T01:00:00Z"
        old = dict(offer(housefun.NAME, "2"), areaDetails={"公設": 5}, detailsAt="2026-01-01T01:00:00Z")
        first = offer(housefun.NAME)
        with httpx.Client(transport=httpx.MockTransport(page)) as session, patch("crawler.fetch.time.sleep"):
            reader = Reader(session, "https://example.org")
            self.assertFalse(enrich_details(reader, housefun, [first], [], today))
            rows = [dict(offer(housefun.NAME, "0"), stale=True), offer(housefun.NAME, price=1490),
                    offer(housefun.NAME, "2"), offer(housefun.NAME, "3", floor="5/10")]
            changed = dict(old, id="3")
            issues = enrich_details(reader, housefun, rows, [first, old, changed], today)
        self.assertEqual(paths, ["/1", "/2"])
        self.assertEqual(issues, {CITIES[0]: "HTTP 403"})
        self.assertEqual(rows[1]["areaDetails"], {"主+陽": 9.79})
        self.assertEqual(rows[1]["price"], 1490)
        self.assertEqual(rows[2]["detailsAt"], old["detailsAt"])
        self.assertNotIn("areaDetails", rows[3])


class SourcesTest(unittest.TestCase):
    def test_robots_and_permission_gates(self):
        def rules(request):
            self.assertEqual(request.url.path, "/robots.txt")
            return httpx.Response(200, text="User-agent: *\nDisallow: /region/")

        with httpx.Client(transport=httpx.MockTransport(rules)) as session:
            self.assertEqual(collect(session, sale591, [], "now", set())[1][0]["state"], "restricted")
            rows, reports = collect(session, housefun, [], "now", set())
        self.assertFalse(rows)
        self.assertTrue(all("robots" in s["note"] for s in reports))

    def test_partial_crawl_keeps_unseen_cached_rows_without_fresh_prices(self):
        html = """<section class="m-list-obj">
            <div class="casename"><a href="/buy/house/42">標題</a></div>
            <address class="address">台北市南港區研究院路</address>
            <span class="discount-price"><i class="number">1,200</i></span>
            <span class="ping-number"><i class="number">24.5</i></span>
            <em class="pattern">2房1廳</em></section>"""

        def page(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            if request.url.params["pg"] == "1":
                return httpx.Response(200, text=html)
            return httpx.Response(403)

        cached = offer(housefun.NAME)
        with httpx.Client(transport=httpx.MockTransport(page)) as session, patch("crawler.fetch.time.sleep"):
            rows, reports = collect(session, housefun, [cached], "t2", set())
        self.assertEqual([s["state"] for s in reports], ["partial", "error"])
        self.assertEqual(rows[0]["price"], 1200)
        self.assertTrue(rows[1]["stale"])
        self.assertEqual(rows[1]["seen"], "t1")
        records = {}
        merge([cached], records, set())
        merge(rows, records, set())
        self.assertEqual(len(records["好房網:1"]["history"]), 1)

    def test_moi_uses_only_real_estate_not_land_or_parking(self):
        content = io.BytesIO()
        with zipfile.ZipFile(content, "w") as archive:
            for code in "af":
                archive.writestr(f"{code}_lvr_land_a.csv", "鄉鎮市區,交易標的,單價元平方公尺\n"
                                 "大安區,土地,100\n大安區,車位,200\n大安區,房地(土地+建物),302500\n")
        rows = moi.parse(content.getvalue())
        self.assertEqual([r["count"] for r in rows], [1, 1])
        self.assertEqual(rows[0]["unit"], 100)
