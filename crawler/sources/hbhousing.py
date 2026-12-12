import json

from ..listing import Listing, normalize

NAME = "住商不動產"
BASE = "https://www.hbhousing.com.tw"


def url(city, page):
    suffix = f"/{page}-page" if page > 1 else ""
    return f"{BASE}/buyhouse/{city.replace('臺', '台')}{suffix}"


def parse(soup, city):
    data = json.loads(soup.select_one("#__NUXT_DATA__").string)
    # Nuxt serializes references as indexes into a flat array.
    group = next(x for x in data if isinstance(x, dict) and "buyHouseListDatas" in x)
    for index in data[group["buyHouseListDatas"]]:
        r = {k: data[i] if i >= 0 else None for k, i in data[index].items()}
        if city not in normalize(r["category"]).split(",") or r["type"] in ("土地", "車位"):
            continue
        sn = r["sn"]
        yield Listing(NAME, sn, f"{BASE}/detail?sn={sn}", city + r["doorplate"],
                      r["salePrice"], r["area"], r["special"],
                      f"{r['floor']}/{r['floorTotal']}" if r["floor"] and r["floorTotal"] else "",
                      r["age"], r["lat"], r["lon"])
