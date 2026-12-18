import math
import re
import unicodedata
from dataclasses import asdict, dataclass

CITIES = ("臺北市", "新北市")

AREA_LABELS = {
    "建物面積", "主建物", "主+陽", "附屬建物", "陽台", "露台", "平台", "雨遮",
    "花台", "其他", "公設", "車位", "地下室", "夾層", "頂樓增建", "增建", "加蓋",
}
AREA_ALIASES = {
    "建物坪數": "建物面積", "主建": "主建物", "共用坪數": "公設",
    "公共設施": "公設", "車位坪數": "車位", "頂樓加蓋": "頂樓增建",
}
KINDS = {
    "公寓": "公寓", "華廈": "華廈", "大樓": "電梯大樓", "電梯大樓": "電梯大樓", "住宅大樓": "電梯大樓",
    "透天": "透天", "透天厝": "透天", "別墅": "別墅", "套房": "套房", "店面": "店面", "店舖": "店面",
    "辦公": "辦公", "辦公室": "辦公", "商辦": "辦公", "辦公商業大樓": "辦公", "廠房": "廠房", "廠辦": "廠辦", "車位": "車位",
}
# Building-type definitions: 公寓 has no elevator; 華廈 and 住宅大樓 do.
ELEVATOR = {"公寓": False, "華廈": True, "電梯大樓": True}


def normalize(value):
    text = unicodedata.normalize("NFKC", str(value or ""))
    return "".join(text.split()).replace("台", "臺")


def number(value):
    if value is None:
        return None
    try:
        n = float(str(value).replace(",", ""))
    except ValueError:
        return None
    return n if math.isfinite(n) else None


def extract(pattern, text):
    match = re.search(pattern, text)
    return match[1] if match else ""


def text(element, selector):
    node = element.select_one(selector)
    return node.get_text(" ", strip=True) if node else ""


def clean_areas(fields):
    """Keep only named building measurements, not ad copy or land area."""
    parts = {}
    for name, raw in fields.items():
        label = normalize(name).replace("臺", "台")
        label = AREA_ALIASES.get(label, label)
        if label not in AREA_LABELS and not re.fullmatch(r"(?:B|地下)?\d{1,3}樓建物", label):
            continue
        value = number(normalize(raw).removesuffix("坪"))
        if value is not None and round(value, 2) > 0:
            parts[label] = round(value, 2)
        elif raw is None and label in ("增建", "加蓋", "頂樓增建"):
            parts[label] = None
    return parts


def features(kind, elevator=None, parking=None):
    """Explicit source flags win; otherwise infer elevators only from defined building types."""
    label = KINDS.get(normalize(kind).replace("臺", "台"))
    if elevator is None:
        elevator = ELEVATOR.get(label)
    if label == "車位":
        parking = True
    return dict(kind=label, elevator=elevator, parking=parking)


@dataclass
class Listing:
    source: str
    id: str
    url: str
    address: str
    price: str | float
    area: str | float
    layout: str = ""
    floor: str = ""
    age: str | float | None = None
    lat: str | float | None = None
    lon: str | float | None = None
    area_details: dict[str, str | float | None] | None = None
    kind: str | None = None
    elevator: bool | None = None
    parking: bool | None = None

    def public(self, city, now):
        address = normalize(self.address)
        district = extract(r"^.{3}([\u4e00-\u9fff]{1,4}?區)", address)
        price, area = number(self.price), number(self.area)
        if (not address.startswith(city) or not district or not price or price < 0
                or not area or area < 0 or not re.fullmatch(r"[\w-]{1,60}", self.id)):
            return None
        # Publish street-level facts only, never ad copy, contact info or house numbers.
        street = extract(r"^([\u4e00-\u9fff0-9]{1,18}?(?:路|街|大道)(?:[一二三四五六七八九十0-9]+段)?)",
                         address[len(city + district):])
        lat, lon = number(self.lat), number(self.lon)
        if not (lat and lon and 24.5 < lat < 25.5 and 121.1 < lon < 122.1):
            lat = lon = None
        row = asdict(self)
        parts = clean_areas(row.pop("area_details") or {})
        if parts:
            row["areaDetails"] = parts
        row.update(features(row.pop("kind"), row.pop("elevator"), row.pop("parking")))
        layout = normalize(row.pop("layout"))
        floor = normalize(self.floor).upper().replace("樓", "").replace("F", "")
        if not re.search(r"\d", floor):
            floor = ""
        row.update(city=city, district=district, address=city + district + street,
                   floor=floor, price=price, area=area, age=number(self.age),
                   unit=round(price / area, 2), seen=now,
                   lat=round(lat, 3) if lat else None, lon=round(lon, 3) if lon else None)
        for key, suffix in (("rooms", "房"), ("halls", "廳"), ("baths", "衛")):
            row[key] = number(extract(r"(\d+(?:\.\d+)?)" + suffix, layout))
        return row


def same_home(a, b):
    if (a["source"] == b["source"] or a["address"] != b["address"]
            or a["address"].endswith("區") or not a["floor"] or a["floor"] != b["floor"]
            or not re.fullmatch(r"B?\d+(?:/\d+)?", a["floor"])
            or abs(a["area"] - b["area"]) > 0.15
            or abs(a["price"] - b["price"]) > min(a["price"], b["price"]) * 0.03):
        return False
    for key in ("rooms", "halls", "baths"):
        if None not in (a[key], b[key]) and a[key] != b[key]:
            return False
    if a["lat"] and b["lat"]:
        return max(abs(a[k] - b[k]) for k in ("lat", "lon")) < 0.0015
    return a["rooms"] is not None and a["rooms"] == b["rooms"] and a["area"] == b["area"]
