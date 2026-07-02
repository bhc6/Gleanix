# -*- coding: utf-8 -*-
"""
Gleanix - Brave Search API Client
Queries WeChat articles and Bilibili videos using site: queries.
"""
from __future__ import annotations

import time
from typing import Optional
import requests

from config import (
    BRAVE_SEARCH_API_KEY,
    BRAVE_SEARCH_ENDPOINT,
    BRAVE_SEARCH_DELAY,
    BRAVE_RESULTS_PER_QUERY,
)
from models import SocialItem


class BraveSearchClient:
    """Client for Brave Search API to search for social items."""

    def __init__(self, api_key: str = BRAVE_SEARCH_API_KEY):
        self.api_key = api_key
        self.headers = {
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
            "X-Subscription-Token": self.api_key,
        }

    def _search(self, query: str) -> Optional[dict]:
        """Execute a search query on Brave Search API."""
        if not self.api_key:
            print("    ⚠ Brave Search API Key not configured. Skipping.")
            return None

        time.sleep(BRAVE_SEARCH_DELAY)
        params = {
            "q": query,
            "count": BRAVE_RESULTS_PER_QUERY,
            "result_filter": "web",
        }
        try:
            resp = requests.get(
                BRAVE_SEARCH_ENDPOINT,
                headers=self.headers,
                params=params,
                timeout=10,
            )
            if resp.status_code == 200:
                return resp.json()
            else:
                print(f"    ⚠ Brave Search API HTTP {resp.status_code}: {resp.text}")
        except Exception as e:
            print(f"    ⚠ Brave Search API error: {e}")
        return None

    def search_wechat_articles(self, name: str, university: str) -> list[SocialItem]:
        """Search WeChat public account articles for a professor."""
        query = f"site:mp.weixin.qq.com {university} {name} (AI 或 人工智能 或 导师 或 课题组 或 招生)"
        print(f"    🔍 Searching WeChat articles for {name}...")
        data = self._search(query)
        if not data:
            return []

        results = []
        web_results = data.get("web", {}).get("results", [])
        for item in web_results:
            title = item.get("title", "")
            url = item.get("url", "")
            description = item.get("description", "")
            
            # Clean title
            title = title.replace(" - 微信公众平台", "").replace(" - 微信", "")
            
            results.append(
                SocialItem(
                    platform="wechat",
                    title=title,
                    url=url,
                    description=description,
                    date="",  # Brave search API may not provide clean pub date
                )
            )
        print(f"      ✓ Found {len(results)} WeChat articles")
        return results

    def search_bilibili_videos(self, name: str, university: str) -> list[SocialItem]:
        """Search Bilibili videos for a professor."""
        query = f"site:bilibili.com/video {university} {name} (AI 或 人工智能 或 演讲 或 报告 或 课程)"
        print(f"    🔍 Searching Bilibili videos for {name}...")
        data = self._search(query)
        if not data:
            return []

        results = []
        web_results = data.get("web", {}).get("results", [])
        for item in web_results:
            title = item.get("title", "")
            url = item.get("url", "")
            description = item.get("description", "")
            
            # Filter to actual video pages
            if "/video/BV" not in url:
                continue

            # Clean title
            title = title.replace("_哔哩哔哩_bilibili", "").replace(" - 视频", "")
            
            results.append(
                SocialItem(
                    platform="bilibili",
                    title=title,
                    url=url,
                    description=description,
                    date="",
                )
            )
        print(f"      ✓ Found {len(results)} Bilibili videos")
        return results
