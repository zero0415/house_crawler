from ..listing import Listing, extract, text

NAME = "有巢氏房屋"
BASE = "https://buy.u-trust.com.tw"
POLICY = "使用或轉載前須取得書面同意"


def url(city, page):
    return f"{BASE}/region/{city.replace('臺', '台')}_c?page={page}"


def parse(soup, city):
    for card in soup.select("li.buy_list_item"):
        link = card.select_one("a.item-caseName[href]")
        if not link:
            continue
        sn = extract(r"/house/(\d+)", link["href"])
        tags = text(card, ".item-tags")
        yield Listing(NAME, sn, f"{BASE}/house/{sn}", text(card, ".item-address"),
                      text(card, ".price_num"), extract(r"建坪\s*([\d.]+)", tags),
                      tags, extract(r"([B\d]+/\d+)樓", tags), extract(r"([\d.]+)年", tags))
