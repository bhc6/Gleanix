from scrapers.base import BaseScraper
class Temp(BaseScraper):
    def scrape(self): return []
t = Temp("casia", "CASIA")
html = t.fetch("http://www.ia.cas.cn/yjy/", use_browser=True)
open("casia_page.html", "w", encoding="utf-8").write(html or "")
t.close_browser()
