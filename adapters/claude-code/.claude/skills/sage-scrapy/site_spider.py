"""Same-site crawler template from the sage-scrapy skill (tested with Scrapy 2.20.0).

Copy this file to the job folder, change parse() for the fields you need, and run:
    START_URL=https://example.org/ DEPTH=2 MAX_PAGES=100 \
        scrapy runspider site_spider.py -O pages.jsonl 2> crawl.log

Environment variables:
    START_URL    first page (required); only links on its host and port are followed
    DEPTH        link depth limit (default 2)
    MAX_PAGES    stop after this many pages (default 100)
    DELAY        seconds between requests to the site (default 1)
    CONCURRENCY  parallel requests to the site (default 2)
    USER_AGENT   default "SAGE-crawler"
    OBSCURA_CDP  Obscura CDP URL, e.g. http://127.0.0.1:9222 (optional)
    JS_URLS      regex; matching URLs are rendered through OBSCURA_CDP
"""
import os
import re
from urllib.parse import urlparse

import scrapy
from scrapy.linkextractors import LinkExtractor

START = os.environ["START_URL"]
DOMAIN = urlparse(START).hostname
ORIGIN = urlparse(START).netloc  # host and port
DELAY = float(os.environ.get("DELAY", "1"))
CDP_URL = os.environ.get("OBSCURA_CDP")          # e.g. http://127.0.0.1:9222
JS_RE = re.compile(os.environ["JS_URLS"]) if os.environ.get("JS_URLS") else None

settings = {
    "ROBOTSTXT_OBEY": True,
    "DEPTH_LIMIT": int(os.environ.get("DEPTH", "2")),
    "CLOSESPIDER_PAGECOUNT": int(os.environ.get("MAX_PAGES", "100")),
    "CONCURRENT_REQUESTS_PER_DOMAIN": int(os.environ.get("CONCURRENCY", "2")),
    "DOWNLOAD_DELAY": DELAY,
    "AUTOTHROTTLE_ENABLED": True,
    "AUTOTHROTTLE_START_DELAY": max(DELAY, 0.1),
    "USER_AGENT": os.environ.get("USER_AGENT", "SAGE-crawler"),
    "FEED_EXPORT_ENCODING": "utf-8",
    "LOG_LEVEL": "INFO",
}
if CDP_URL:
    settings.update({
        "DOWNLOAD_HANDLERS": {
            "http": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
            "https": "scrapy_playwright.handler.ScrapyPlaywrightDownloadHandler",
        },
        "PLAYWRIGHT_CDP_URL": CDP_URL,
    })


class SiteSpider(scrapy.Spider):
    name = "site"
    allowed_domains = [DOMAIN]
    custom_settings = settings
    links = LinkExtractor()  # allow_domains fails when the URL has a port

    def request(self, url):
        meta = {"playwright": True} if CDP_URL and JS_RE and JS_RE.search(url) else {}
        return scrapy.Request(url, callback=self.parse, meta=meta)

    async def start(self):
        yield self.request(START)  # not dont_filter, so it is not read twice

    def parse(self, response):
        text = response.css("body *:not(script):not(style)::text").getall()
        yield {
            "url": response.url,
            "depth": response.meta.get("depth", 0),
            "rendered": bool(response.meta.get("playwright")),
            "title": response.css("title::text").get(),
            "h1": response.css("h1::text").get(),
            "text": " ".join(t.strip() for t in text if t.strip()),
        }
        for link in self.links.extract_links(response):
            if urlparse(link.url).netloc == ORIGIN:
                yield self.request(link.url)
