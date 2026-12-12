import json

from ..listing import Listing

NAME = "信義房屋"
BASE = "https://www.sinyi.com.tw"
POLICY = "服務條款限制未授權公開展示"


def url(city, page):
    area = "Taipei" if city == "臺北市" else "NewTaipei"
    return f"{BASE}/buy/list/{area}-city/default-desc/{page}"


def parse(soup, city):
    data = json.loads(soup.select_one("#__NEXT_DATA__").string)
    for r in data["props"]["initialReduxState"]["buyReducer"]["list"]:
        if r.get("isOff") or r.get("isSimilar"):
            continue
        sn = r["houseNo"]
        yield Listing(NAME, sn, f"{BASE}/buy/house/{sn}", r["address"],
                      r["totalPrice"], r["areaBuilding"], r["layout"],
                      f"{r['floor']}/{r['totalfloor']}", str(r["age"]).rstrip("年"),
                      r["latitude"], r["longitude"])
