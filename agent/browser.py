# -*- coding: utf-8 -*-
"""
Headless Chromium rendering (Playwright).

Why: plain HTTP fetching cannot see JS-rendered content — which today is a
large share of first-hand sources (SPAs, dashboards, social threads, docs
portals). This module keeps ONE shared headless Chromium instance per run
and opens an isolated context per page load.

Read-only by design: research agents can render and read pages, nothing else.
Requires: pip install playwright && playwright install chromium
Optional (recommended for anti-bot): pip install playwright-stealth
"""
import asyncio
import random

from bs4 import BeautifulSoup

import config
from agent import net

# Realistic viewport sizes to randomize per context (defeats fixed-fingerprint
# detection that flags every headless session sharing one resolution).
_VIEWPORTS = [(1920, 1080), (1536, 864), (1440, 900), (1366, 768), (1600, 900)]
_TIMEZONES = ["America/New_York", "America/Chicago", "Europe/London",
              "Asia/Shanghai", "America/Los_Angeles"]

_playwright = None
_browser = None
_start_lock = asyncio.Lock()
_page_sem = asyncio.Semaphore(config.BROWSER_CONCURRENCY)


async def _ensure_browser():
    """Start the shared Chromium instance on first use, with anti-detection
    launch flags and (if configured) a rotating proxy."""
    global _playwright, _browser
    async with _start_lock:
        if _browser is not None:
            return _browser
        from playwright.async_api import async_playwright  # may raise ImportError
        _playwright = await async_playwright().start()
        launch_kwargs = {
            "headless": True,
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
            ],
        }
        proxy = net.playwright_proxy()
        if proxy:
            launch_kwargs["proxy"] = proxy
        _browser = await _playwright.chromium.launch(**launch_kwargs)
        return _browser


# Minimal built-in fingerprint shim, used only when playwright-stealth is not
# installed. playwright-stealth is far more thorough; install it for best yield:
#   pip install playwright-stealth
_STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
Object.defineProperty(navigator, 'plugins', {get: () => [1,2,3,4,5]});
Object.defineProperty(navigator, 'languages', {get: () => ['en-US','en']});
window.chrome = window.chrome || {runtime: {}};
const _q = window.navigator.permissions && window.navigator.permissions.query;
if (_q) {
  window.navigator.permissions.query = (p) => (
    p && p.name === 'notifications'
      ? Promise.resolve({state: Notification.permission})
      : _q(p)
  );
}
"""

_stealth_apply = None
_stealth_probed = False


def _probe_stealth():
    """Resolve a callable `apply(page)` for whichever playwright-stealth is
    installed: v2.x (Stealth().apply_stealth_async) or v1.x (stealth_async).
    Returns None if the library is absent."""
    try:
        # v2.x API (maintained line).
        from playwright_stealth import Stealth
        _stealth = Stealth()

        async def _apply(pg):
            await _stealth.apply_stealth_async(pg)
        return _apply
    except Exception:
        pass
    try:
