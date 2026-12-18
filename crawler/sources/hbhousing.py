import json
import re

from ..listing import Listing, normalize

NAME = "住商不動產"
BASE = "https://www.hbhousing.com.tw"


def url(city, page):
    suffix = f"/{page}-page" if page > 1 else ""
    return f"{BASE}/buyhouse/{city.replace('臺', '台')}{suffix}"


def unpack(data, index):
    # Nuxt serializes references as indexes into a flat array.
    return {k: data[i] if i >= 0 else None for k, i in data[index].items()}


def area_fields(data, r):
    fields = {
        "建物面積": r.get("area"), "主建物": r.get("mainArea"),
        "附屬建物": r.get("affiliatedArea"),
    }
    for index in r.get("affiliatedDetails") or []:
        part = unpack(data, index)
        fields[part["name"]] = part["area"]
    fields.update({"公設": r.get("publicFacilityArea"), "車位": r.get("parkingArea"),
                   "地下室": r.get("basementArea")})
    # rooftopAddition usually describes the layout, not a measurement.
    roof = normalize(r.get("rooftopAddition"))
    if re.fullmatch(r"[\d,.]+坪", roof):
        fields["頂樓增建"] = roof
    elif re.search(r"[1-9]\d*(?:房|廳|衛)", roof):
        fields["加蓋"] = None
    return fields


def detail_record(soup, sn):
    script = soup.select_one("#__NUXT_DATA__")
    if not script:
        return None, None
    data = json.loads(script.string)
    for index, item in enumerate(data):
        if isinstance(item, dict) and "mainArea" in item and "sn" in item:
            record = unpack(data, index)
            if record["sn"] == sn:
                return data, record
    return None, None


def parse_areas(soup, sn):
    data, record = detail_record(soup, sn)
    return area_fields(data, record) if record else {}


def flag(value):
    return {"1": True, "Y": True, "0": False, "N": False}.get(str(value).strip().upper())


def parse_details(soup, sn):
    data, record = detail_record(soup, sn)
    if not record:
        return {}
    return dict(areas=area_fields(data, record), kind=record.get("style"),
                elevator=flag(record.get("elevator_YN")), parking=flag(record.get("parking_YN")))


def parse(soup, city):
    data = json.loads(soup.select_one("#__NUXT_DATA__").string)
    group = next(x for x in data if isinstance(x, dict) and "buyHouseListDatas" in x)
    for index in data[group["buyHouseListDatas"]]:
        r = unpack(data, index)
        if city not in normalize(r["category"]).split(",") or r["type"] in ("土地", "車位"):
            continue
        sn = r["sn"]
        yield Listing(NAME, sn, f"{BASE}/detail?sn={sn}", city + r["doorplate"],
                      r["salePrice"], r["area"], r["special"],
                      f"{r['floor']}/{r['floorTotal']}" if r["floor"] and r["floorTotal"] else "",
                      r["age"], r["lat"], r["lon"], area_details=area_fields(data, r),
                      kind=r.get("style"), parking=False if normalize(r.get("parking")) == "無" else None)
