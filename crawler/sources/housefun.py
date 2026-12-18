import re
from urllib.parse import urlsplit

from ..listing import Listing, extract, normalize, text

NAME = "好房網"
BASE = "https://buy.housefun.com.tw"


def url(city, page):
    return f"{BASE}/region/{city.replace('臺', '台')}_c?od=PostDateDown&pg={page}"


def parse_areas(soup, sn):
    canonical = soup.select_one('link[rel="canonical"][href]')
    if canonical and urlsplit(canonical["href"]).path.rstrip("/") != f"/buy/house/{sn}":
        return {}
    heading = soup.find("p", string=re.compile(r"^\s*坪數資訊\s*$"))
    section = heading.find_parent("li") if heading else None
    if not section:
        return {}
    fields = {}
    for item in section.select("li"):
        # Keep a subtotal separate from its nested balcony and other rows.
        row = "".join(s for s in item.strings if s.find_parent("li") is item)
        match = re.fullmatch(r"(.+?):?([\d,]+(?:\.\d+)?)坪", normalize(row))
        if match:
            fields[match[1]] = match[2]
    return fields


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
