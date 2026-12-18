from ..listing import Listing, extract, normalize, text

NAME = "永慶房屋"
BASE = "https://buy.yungching.com.tw"
POLICY = "禁止未經書面同意轉貼節錄"


def url(city, page):
    return f"{BASE}/list/{city.replace('臺', '台')}-_c?pg={page}"


def parse(soup, city):
    for card in soup.select('.search-result-list a[href^="house/"]'):
        sn = extract(r"^house/(\d+)", card["href"])
        main = normalize(text(card, ".mainArea"))
        yield Listing(NAME, sn, f"{BASE}/house/{sn}", text(card, ".address"),
                      text(card, ".price"), text(card, ".regArea").removeprefix("建坪"),
                      text(card, ".room"), text(card, ".floor"),
                      extract(r"([\d.]+)年", text(card, ".case-info")),
                      area_details={"主+陽": extract(r"^主\+陽([\d,.]+)", main)})
