import json

from ..listing import Listing, normalize

NAME = "台灣房屋"
BASE = "https://www.twhg.com.tw"
POLICY = "網站禁止轉載，部分列表回覆 Request Rejected"


def url(city, page):
    area = "taipei" if city == "臺北市" else "new-taipei"
    return f"{BASE}/buy/list/{area}-city/recomended-desc?page={page}"


def parse(soup, city):
    if city not in normalize(soup.title.text):
        return
    data = json.loads(soup.select_one("#__NUXT_DATA__").string)
    group = next(x for x in data if isinstance(x, dict) and "getListData" in x)
    for index in data[data[group["getListData"]]["data"]]:
        r = {k: data[i] if i >= 0 else None for k, i in data[index].items()}
        sn = r["mandate_number"]
        yield Listing(NAME, sn, f"{BASE}/buy/{sn}", city + r["zone"] + r["address"],
                      r["current_price"], r["full_building_ping"], r["house_layout"])
