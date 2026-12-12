import math
import re
import unicodedata
from dataclasses import asdict, dataclass

CITIES = ("臺北市", "新北市")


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
