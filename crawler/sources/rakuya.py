import json
from urllib.parse import urljoin, urlsplit

from ..listing import Listing, extract, normalize

NAME = "樂屋網"
BASE = "https://www.rakuya.com.tw"


def url(city, page):
    code = 0 if city == "臺北市" else 2
    return f"{BASE}/sell/result?city={code}&page={page}"


def parse(soup, city):
    if not soup.title or city not in normalize(soup.title.text):
        return
    # Only accept explicit units in public structured offers. No challenge handling.
    for script in soup.select('script[type="application/ld+json"]'):
        data = json.loads(script.string)
        for group in data if isinstance(data, list) else [data]:
            for entry in group.get("itemListElement", []):
                item = entry.get("item", entry)
                if not isinstance(item, dict):
                    continue
                offer, area = item.get("offers", {}), item.get("floorSize", {})
                link = urljoin(BASE, item.get("url", ""))
                if (urlsplit(link).hostname != "www.rakuya.com.tw" or not link.startswith("https://")
                        or offer.get("priceCurrency") != "TWD" or area.get("unitCode") != "MTK"):
                    continue
                address = item["address"]
                yield Listing(NAME, extract(r"/sell_item/(?:info\?ehid=)?([\w-]+)", link),
                              link, address["addressRegion"] + address["streetAddress"],
                              float(offer["price"]) / 10000, float(area["value"]) * 0.3025)
