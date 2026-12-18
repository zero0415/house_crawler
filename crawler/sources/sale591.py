import os

from ..listing import Listing, extract, normalize, text

NAME = "591 售屋"
BASE = "https://sale.591.com.tw"
POLICY = "服務條款要求先取得自動抓取及使用授權"


def url(city, page):
    region = 1 if city == "臺北市" else 3
    return f"{BASE}/list?regionid={region}&shType=list&type=2&page={page}"


def render(link, agent):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL"))
        try:
            tab = browser.new_page(user_agent=agent)
            response = tab.goto(link, wait_until="domcontentloaded")
            if not response or not response.ok:
                raise ValueError(f"瀏覽器 HTTP {response.status if response else '無回應'}")
            tab.wait_for_selector(".ware-item__header a", timeout=15000)
            return tab.content()
        finally:
            browser.close()


def parse(soup, city):
    if city not in normalize(soup.title.text):
        return
    for card in soup.select(".ware-item"):
        link = card.select_one(".ware-item__header a[href]")
        if not link:
            continue
        sn = extract(r"/detail/2/(\d+)\.html", link["href"])
        attrs = text(card, ".ware-item__attrs")
        address = text(card, ".ware-item__section").rstrip("-") + text(card, ".ware-item__address")
        yield Listing(NAME, sn, f"{BASE}/home/house/detail/2/{sn}.html", city + address,
                      text(card, ".ware-item__price-value"), extract(r"權狀([\d.]+)坪", attrs),
                      attrs, extract(r"([B\d]+F/\d+F)", attrs), extract(r"([\d.]+)年", attrs),
                      area_details={"主建物": extract(r"主建(?:物)?\s*([\d,.]+)坪", attrs)})
