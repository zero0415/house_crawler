import json
import re
from urllib.parse import urlsplit

from ..listing import Listing, extract, features, normalize, text

NAME = "好房網"
BASE = "https://buy.housefun.com.tw"


def url(city, page):
    return f"{BASE}/region/{city.replace('臺', '台')}_c?od=PostDateDown&pg={page}"


def same_page(soup, sn):
    canonical = soup.select_one('link[rel="canonical"][href]')
    return not canonical or urlsplit(canonical["href"]).path.rstrip("/") == f"/buy/house/{sn}"


def section(soup, title):
    heading = soup.find("p", string=re.compile(rf"^\s*{title}\s*$"))
    return heading.find_parent("li") if heading else None


def own_rows(node):
    # Keep a subtotal separate from its nested balcony and other rows.
    for item in node.select("li") if node else []:
        yield normalize("".join(s for s in item.strings if s.find_parent("li") is item))


def house_data(soup, sn):
    for script in soup.find_all("script"):
        code = script.string or ""
        start = code.find("ltm_data")
        if start < 0:
            continue
        try:
            data, _ = json.JSONDecoder().raw_decode(code, code.index("{", start))
        except ValueError:
            return {}
        page = data.get("pagedata") if isinstance(data, dict) else None
        if isinstance(page, dict) and str(page.get("id")) == sn:
            return page.get("house_data") or {}
        return {}
    return {}


def parse_areas(soup, sn):
    if not same_page(soup, sn):
        return {}
    fields = {}
    for row in own_rows(section(soup, "坪數資訊")):
        match = re.fullmatch(r"(.+?):?([\d,]+(?:\.\d+)?)坪", row)
        if match:
            fields[match[1]] = match[2]
    return fields


def parse_details(soup, sn):
    if not same_page(soup, sn):
        return {}
    house = house_data(soup, sn)
    basics = list(own_rows(section(soup, "基本資訊")))
    elevator = None
    for row in basics:
        match = re.fullmatch(r"(\d+)部電梯", row)
        if match:
            elevator = int(match[1]) > 0
        elif row == "無電梯":
            elevator = False
    kind = house.get("type") or next((row for row in basics if features(row)["kind"]), None)
    spaces = str(house.get("parking_space") or "")
    parking = True if (spaces.isdigit() and int(spaces) > 0) or section(soup, "車位資訊") else None
    return dict(areas=parse_areas(soup, sn), kind=kind, elevator=elevator, parking=parking)


def parse(soup, city):
    for card in soup.select("section.m-list-obj"):
        link = card.select_one(".casename a[href]")
        if not link:
            continue
        sn = extract(r"^/buy/house/(\d+)", link["href"])
        point = card.select_one(".address-map [data-latitude]") or {}
        yield Listing(NAME, sn, f"{BASE}/buy/house/{sn}", text(card, ".address"),
                      text(card, ".discount-price .number"), text(card, ".ping-number .number"),
                      text(card, ".pattern"), text(card, ".floor"),
                      lat=point.get("data-latitude"), lon=point.get("data-longitude"))
