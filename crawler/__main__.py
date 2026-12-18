import argparse
import os
import re
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

import httpx

from .fetch import PAGES, Reader, Unavailable, access_denied, client, reason
from .listing import CITIES, clean_areas, features
from .sources import SITES, moi
from .store import export_sqlite, key, load, merge, save

DETAILS = ("areaDetails", "kind", "elevator", "parking", "detailsAt")


def empty_reason(soup, skipped):
    if skipped:
        return f"本頁 {skipped} 筆資料缺少必要欄位或不符城市"
    title = soup.title.get_text(strip=True) if soup.title else ""
    labels = re.findall(r"[\u4e00-\u9fffA-Za-z0-9 ]+", title)
    print(f"未辨識物件：標題 {' '.join(labels)[:60]!r}，連結 {len(soup.select('a[href]'))} 個")
    if not soup.select_one("a[href]"):
        return "回應不含公開列表連結，未取得靜態資料"
    return "無可辨識的售屋列表，可能頁面改版或無資料"


def enrich_details(reader, site, rows, previous, now, blocked=""):
    cached = {key(r): r for r in previous if r.get("detailsAt")}
    issues = {}
    for row in rows:
        if row.get("stale"):
            continue
        listed = row.get("areaDetails", {})
        old = cached.get(key(row))
        if (old and all(old[k] == row[k] for k in ("address", "floor", "area"))
                and listed.items() <= old.get("areaDetails", {}).items()
                and row.get("kind") in (None, old.get("kind"))):
            row.update({k: old[k] for k in DETAILS if k in old})
            if old["detailsAt"][:10] == now[:10]:
                continue
        if blocked:
            issues[row["city"]] = blocked
            continue
        try:
            found = site.parse_details(reader.document(row["url"]), row["id"])
            parts = clean_areas(found.get("areas", {}))
            facts = features(found.get("kind") or row.get("kind"), found.get("elevator"), found.get("parking"))
            if not parts and not any(v is not None for v in facts.values()):
                raise Unavailable("詳情頁未列可辨識的資料")
            for name, value in listed.items():
                parts.setdefault(name, value)
            if parts:
                row["areaDetails"] = parts
            row.update({k: v for k, v in facts.items() if v is not None}, detailsAt=now)
        except (httpx.HTTPError, Unavailable, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            error = reason(exc)
            issues[row["city"]] = error
            print(site.NAME, row["id"], "詳情未更新：", error)
            if access_denied(exc) or isinstance(exc, httpx.RequestError):
                blocked = error
    return issues


def collect(session, site, previous, now, authorized):
    name = site.NAME
    if hasattr(site, "POLICY") and site.__name__.split(".")[-1] not in authorized:
        return [], [dict(name=name, state="restricted", note=site.POLICY, count=0)]
    rows, statuses = [], []
    reader = None
    blocked = ""
    for city in CITIES:
        found = {}
        count = skipped = 0
        error = f"前次請求 {blocked}，本市未再請求" if blocked else ""
        if not blocked:
            try:
                reader = reader or Reader(session, site.BASE)
                for page in range(1, PAGES + 1):
                    soup = reader.page(site, city, page)
                    page_rows = {}
                    before = skipped
                    for listing in site.parse(soup, city):
                        row = listing.public(city, now)
                        if row:
                            page_rows[key(row)] = row
                        else:
                            skipped += 1
                    if not page_rows:
                        raise Unavailable(empty_reason(soup, skipped - before))
                    if page_rows.keys() <= found.keys():
                        raise Unavailable("分頁內容重複")
                    found.update(page_rows)
                    count += 1
            except Exception as exc:  # A parser or network failure must not stop other sites.
                error = reason(exc)
                if not isinstance(exc, (Unavailable, httpx.HTTPError)):
                    traceback.print_exc()
                if access_denied(exc):
                    blocked = error
        total = len(found)
        if error:
            for row in previous:
                if row["source"] == name and row["city"] == city and key(row) not in found:
                    found[key(row)] = dict(row, stale=True)
        rows.extend(found.values())
        statuses.append(dict(name=name, city=city, count=total, pages=count, skipped=skipped,
                             cached=len(found) - total, note=error or "僅顯示前三頁樣本",
                             state=("partial" if total else "error") if error else "ok"))
    # Fetch unique detail pages only after both cities' search results are secured.
    if reader and hasattr(site, "parse_details"):
        issues = enrich_details(reader, site, rows, previous, now, blocked)
        for report in statuses:
            if report["city"] in issues:
                report["note"] += f"；部分物件詳情未更新：{issues[report['city']]}"
    return rows, statuses


def run(root, sqlite):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    snapshot = root / "site" / "data.json"
    archive = root / "data" / "history.json"
    old = load(snapshot, {})
    records = load(archive, {})
    if snapshot.exists() != archive.exists() or (old.get("homes") and not records):
        raise ValueError("快照與歷史資料不一致，請還原同一次的兩份 JSON")
    previous = [offer for home in old.get("homes", []) for offer in home["offers"]]
    previous = [{k: v for k, v in x.items() if k != "changes"} for x in previous]
    baseline = {(r["last"]["source"], r["last"]["city"]) for r in records.values()}
    authorized = set(os.getenv("LICENSED_SOURCES", "").split(","))
    rows, statuses = [], []
    with client() as session:
        for site in SITES:
            items, reports = collect(session, site, previous, now, authorized)
            rows.extend(items)
            statuses.extend(reports)
        sales, sales_date = old.get("sales", []), old.get("salesDate")
        try:
            sales = moi.parse(Reader(session, moi.BASE).request(moi.URL).content)
            sales_date = now
            statuses.append(dict(name=moi.NAME, state="ok", note="當期房地買賣",
                                 count=sum(r["count"] for r in sales)))
        except Exception as exc:
            traceback.print_exc()
            statuses.append(dict(name=moi.NAME, state="error", note=reason(exc), count=0,
                                 cached=sum(r["count"] for r in sales)))
    for s in statuses:
        print(s["name"], s.get("city", ""), s["state"], s["count"], s["note"], flush=True)
    homes = merge(rows, records, baseline)
    save(archive, records)
    save(snapshot, dict(updated=now, homes=homes, statuses=statuses, sales=sales, salesDate=sales_date))
    if sqlite:
        export_sqlite(records, root / "houses.sqlite")
    print(f"去重後 {len(homes)} 組，本次新增 {sum(h['new'] for h in homes)} 組")
    return 0 if any(not r.get("stale") for r in rows) else 2


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--sqlite", action="store_true")
    args = parser.parse_args()
    sys.exit(run(args.root, args.sqlite))
