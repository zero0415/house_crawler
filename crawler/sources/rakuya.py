import json
import re
from collections import Counter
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
    cards = soup.select('a[href*="/sell_item/"]')
    print("樂屋網公開列表連結數", len(cards))
    if cards:
        parents = [p for p in cards[0].parents if p.name not in ("html", "body")]
        print("列表結構", [(p.name, p.get("class", [])) for p in parents[:5]])
        container = next((p for p in parents if "坪" in p.text and "萬" in p.text), None)
        if container:
            print("卡片欄位", [c for c, n in Counter(
                c for t in container.select("[class]") for c in t["class"]
                if re.fullmatch("[a-zA-Z_-]+", c)).most_common(50)])
    else:
        print("結構化資料", [(s.get("type"), s.get("id"), len(s.text))
                           for s in soup.select("script:not([src])") if len(s.text) > 2000][:12])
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
