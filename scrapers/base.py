# -*- coding: utf-8 -*-
"""
Gleanix - Base Scraper
Common functionality for all university website scrapers.
"""
from __future__ import annotations

import random
import re
import time
from abc import ABC, abstractmethod
from typing import Optional
from urllib.parse import urljoin, urlparse

from curl_cffi import requests
from bs4 import BeautifulSoup, Tag
from fake_useragent import UserAgent

from config import (
    REQUEST_DELAY_MIN, REQUEST_DELAY_MAX,
    REQUEST_TIMEOUT, MAX_RETRIES, USER_AGENT_ROTATE,
)
from models import Professor

# Shared UserAgent instance
try:
    _ua = UserAgent(fallback="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
except Exception:
    _ua = None


class BaseScraper(ABC):
    """
    Base class for university website scrapers.
    
    Provides:
    - HTTP request handling with retry, delay, and UA rotation (via curl_cffi Chrome impersonation)
    - HTML parsing helpers
    - Chinese encoding detection
    - Common text extraction utilities
    """

    def __init__(self, university_key: str, university_name: str):
        self.university_key = university_key
        self.university_name = university_name
        self.session = requests.Session()
        self._request_count = 0

    # ----------------------------------------------------------------
    # HTTP
    # ----------------------------------------------------------------

    def _get_headers(self) -> dict:
        """Get request headers with optional UA rotation."""
        ua_string = (
            _ua.random if _ua and USER_AGENT_ROTATE
            else "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                 "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
        )
        return {
            "User-Agent": ua_string,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
        }

    def _polite_delay(self):
        """Sleep for a random duration to be polite."""
        delay = random.uniform(REQUEST_DELAY_MIN, REQUEST_DELAY_MAX)
        time.sleep(delay)

    def fetch(self, url: str, encoding: Optional[str] = None) -> Optional[str]:
        """
        Fetch a URL with retry logic and polite delay using curl_cffi.
        Returns the page HTML as a string, or None on failure.
        """
        self._polite_delay()
        self._request_count += 1

        for attempt in range(MAX_RETRIES):
            try:
                resp = self.session.get(
                    url,
                    headers=self._get_headers(),
                    timeout=REQUEST_TIMEOUT,
                    allow_redirects=True,
                    verify=False, # Disable SSL certificate validation
                    impersonate="chrome", # Mimic Chrome TLS fingerprint
                )
                if resp.status_code == 200:
                    # Handle Chinese encodings
                    if encoding:
                        resp.encoding = encoding
                    else:
                        # Try to detect from content or headers
                        resp.encoding = resp.apparent_encoding or "utf-8"
                    return resp.text
                elif resp.status_code == 429:
                    wait = (2 ** attempt) + random.uniform(1, 3)
                    print(f"    ⚠ Rate limited on {url}, waiting {wait:.1f}s...")
                    time.sleep(wait)
                else:
                    print(f"    ⚠ HTTP {resp.status_code} for {url}")
                    if attempt < MAX_RETRIES - 1:
                        time.sleep(2 ** attempt)
            except requests.exceptions.Timeout:
                print(f"    ⚠ Timeout for {url} (attempt {attempt + 1}/{MAX_RETRIES})")
                time.sleep(2 ** attempt)
            except requests.exceptions.RequestException as e:
                print(f"    ⚠ Request error for {url}: {e}")
                if attempt < MAX_RETRIES - 1:
                    time.sleep(2 ** attempt)
        return None

    def fetch_soup(self, url: str, encoding: Optional[str] = None) -> Optional[BeautifulSoup]:
        """Fetch a URL and return a BeautifulSoup object."""
        html = self.fetch(url, encoding=encoding)
        if html:
            return BeautifulSoup(html, "lxml")
        return None

    # ----------------------------------------------------------------
    # Text Extraction Helpers
    # ----------------------------------------------------------------

    @staticmethod
    def clean_text(text: str) -> str:
        """Clean extracted text: strip whitespace, normalize spaces."""
        if not text:
            return ""
        text = re.sub(r'\s+', ' ', text).strip()
        # Remove common noise characters
        text = text.replace('\xa0', ' ').replace('\u3000', ' ')
        return text.strip()

    @staticmethod
    def extract_email(text: str) -> str:
        """Extract first email address from text."""
        match = re.search(r'[\w.+-]+@[\w-]+\.[\w.-]+', text)
        return match.group(0) if match else ""

    @staticmethod
    def extract_phone(text: str) -> str:
        """Extract phone number from text."""
        match = re.search(r'(?:010-?|86-?)?\d{7,11}', text)
        return match.group(0) if match else ""

    @staticmethod
    def split_research_areas(text: str) -> list[str]:
        """Split research areas string into a list."""
        if not text:
            return []
        # Common delimiters in Chinese academic pages
        areas = re.split(r'[,，;；、/\|]', text)
        return [a.strip() for a in areas if a.strip()]

    @staticmethod
    def extract_title(text: str) -> str:
        """Extract academic title from text."""
        titles = [
            "院士", "讲席教授", "长聘教授", "特聘教授",
            "教授", "副教授", "助理教授", "讲师",
            "研究员", "副研究员", "助理研究员",
            "高级工程师", "工程师",
            "博士生导师", "硕士生导师",
        ]
        for t in titles:
            if t in text:
                return t
        return ""

    def make_absolute_url(self, base_url: str, relative_url: str) -> str:
        """Convert a relative URL to absolute."""
        if not relative_url:
            return ""
        if relative_url.startswith(("http://", "https://")):
            return relative_url
        return urljoin(base_url, relative_url)

    # ----------------------------------------------------------------
    # Abstract Interface
    # ----------------------------------------------------------------

    @abstractmethod
    def scrape(self) -> list[Professor]:
        """
        Scrape all faculty from this university.
        Returns a list of Professor objects.
        """
        pass

    def scrape_department(self, dept_config: dict) -> list[Professor]:
        """
        Scrape a single department. Override in subclasses.
        dept_config has keys: name, url, faculty_url
        """
        return []
