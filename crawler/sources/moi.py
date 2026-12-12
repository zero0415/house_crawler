import csv
import io
import statistics
import zipfile
from collections import defaultdict

from ..listing import CITIES, number

NAME = "內政部實價登錄"
BASE = "https://plvr.land.moi.gov.tw"
URL = BASE + "/Download?type=zip&fileName=lvr_landcsv.zip"


def parse(content):
    result = []
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        for code, city in zip(("a", "f"), CITIES):
            prices = defaultdict(list)
            with archive.open(f"{code}_lvr_land_a.csv") as file:
                for row in csv.DictReader(io.TextIOWrapper(file, encoding="utf-8-sig")):
                    if not row["交易標的"].startswith("房地"):
                        continue
                    unit = number(row["單價元平方公尺"])
                    if unit and unit > 0:
                        prices[row["鄉鎮市區"]].append(unit / 0.3025 / 10000)
            if not prices:
                raise ValueError(f"{city}無可用成交資料")
            for district, values in sorted(prices.items()):
                result.append(dict(city=city, district=district, count=len(values),
                                   unit=round(statistics.median(values), 2)))
    return result
