import ssl
import time
from urllib.parse import urljoin, urlsplit

import httpx
import truststore
from bs4 import BeautifulSoup
from protego import Protego

AGENT = "HouseCrawler/1.0 (+https://github.com/zero0415/house_crawler)"
PAGES = 3


class Unavailable(Exception):
    pass


def client():
    return httpx.Client(headers={"User-Agent": AGENT}, timeout=25,
                        verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT))


class Reader:
    def __init__(self, session, base):
        self.session = session
        self.base = base
        self.delay = 2
        self.last = 0
        rules = self.request(base + "/robots.txt", robots=True)
        self.rules = Protego.parse(rules.text.lstrip("\ufeff") if rules.status_code != 404 else "")
        self.delay = max(self.delay, self.rules.crawl_delay(AGENT) or 0)

    def wait(self):
        time.sleep(max(0, self.last + self.delay - time.monotonic()))
        self.last = time.monotonic()

    def check(self, url):
        if not url.startswith(self.base + "/"):
            raise Unavailable("非原站 HTTPS 重新導向，停止抓取")
        if not self.rules.can_fetch(str(httpx.URL(url)), AGENT):
            raise Unavailable("robots.txt 不允許此路徑")

    def request(self, url, robots=False):
        for _ in range(4):
            if not robots:
                self.check(url)
            for attempt in range(2):
                self.wait()
                try:
                    response = self.session.get(url)
                except (httpx.TimeoutException, httpx.NetworkError):
                    if attempt:
                        raise
                    continue
                if attempt or response.status_code not in (502, 503, 504) or "retry-after" in response.headers:
                    break
            if response.is_redirect:
                url = urljoin(url, response.headers["location"])
                if urlsplit(url).netloc != urlsplit(self.base).netloc or not url.startswith("https://"):
                    raise Unavailable("重新導向至其他主機或非 HTTPS")
                continue
            if robots and response.status_code == 404:
                return response
            response.raise_for_status()
            return response
        raise Unavailable("重新導向次數過多")

    def page(self, site, city, page):
        return self.document(site.url(city, page), getattr(site, "render", None))

    def document(self, url, render=None):
        if render:
            self.check(url)
            self.wait()
            html = render(url, AGENT)
        else:
            html = self.request(url).text
        soup = BeautifulSoup(html, "html.parser")
        title = soup.title.get_text(strip=True).lower() if soup.title else ""
        if any(s in title for s in ("request rejected", "just a moment", "access denied", "驗證碼")):
            raise Unavailable("網站拒絕存取或要求驗證")
        return soup


def access_denied(error):
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code in (401, 403, 429)
    return isinstance(error, Unavailable) and ("驗證" in str(error) or "robots" in str(error))


def reason(error):
    if isinstance(error, httpx.HTTPStatusError):
        return f"HTTP {error.response.status_code}"
    if isinstance(error, Unavailable):
        return str(error)
    if isinstance(error, httpx.RequestError):
        return f"連線失敗：{type(error).__name__}"
    return f"資料或頁面解析失敗：{type(error).__name__}"
