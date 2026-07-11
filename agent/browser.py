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
        # v1.x API.
        from playwright_stealth import stealth_async as _sa

        async def _apply(pg):
            await _sa(pg)
        return _apply
    except Exception:
        return None


async def _apply_stealth(page):
    """Apply playwright-stealth (v1 or v2) if installed; otherwise fall back to
    a minimal built-in init script so we degrade gracefully."""
    global _stealth_apply, _stealth_probed
    if not _stealth_probed:
        _stealth_probed = True
        _stealth_apply = _probe_stealth()
    try:
        if _stealth_apply is not None:
            await _stealth_apply(page)
        else:
            await page.add_init_script(_STEALTH_JS)
    except Exception:
        # Any stealth-lib hiccup → our own shim, never crash the render.
        try:
            await page.add_init_script(_STEALTH_JS)
        except Exception:
            pass


async def render_page(url: str, max_chars: int = None) -> str:
    """Render a URL in headless Chromium and return the visible text."""
    max_chars = max_chars or config.FETCH_MAX_CHARS
    try:
        browser = await _ensure_browser()
    except ImportError:
        return ("[ERROR] Playwright is not installed. Run: "
                "pip install playwright && playwright install chromium")
    except Exception as e:
        return f"[ERROR] Could not start headless Chromium: {e}"

    await net.throttle(url)
    async with _page_sem:
        context = None
        try:
            vw, vh = random.choice(_VIEWPORTS)
            context = await browser.new_context(
                user_agent=net.pick_user_agent(),
                locale="en-US",
                timezone_id=random.choice(_TIMEZONES),
                viewport={"width": vw, "height": vh},
                extra_http_headers={"Accept-Language": "en-US,en;q=0.9"},
            )
            page = await context.new_page()

            # Mask headless fingerprints (navigator.webdriver, plugins, chrome
            # object, WebGL vendor, …). Prefer playwright-stealth if installed;
            # otherwise apply a minimal built-in shim so we degrade gracefully.
            if getattr(config, "STEALTH_ENABLED", True):
                await _apply_stealth(page)

            await page.goto(url, timeout=config.BROWSER_TIMEOUT * 1000,
                            wait_until="domcontentloaded")
            # Give SPAs a moment to hydrate.
            await page.wait_for_timeout(config.BROWSER_SETTLE_MS)
            html = await page.content()
        except Exception as e:
            return f"[ERROR] Chromium failed to render {url}: {e}"
        finally:
            if context is not None:
                try:
                    await context.close()
                except Exception:
                    pass

    # A rendered Cloudflare/CAPTCHA interstitial is not content — flag it so
    # fetch_page escalates to the unblocker tier instead of caching junk.
    if net.looks_blocked(200, html):
        return f"[BLOCKED] Chromium reached {url} but hit an anti-bot challenge."

    soup = BeautifulSoup(html, "html.parser")
    for junk in soup(["script", "style", "nav", "footer", "header", "aside", "noscript"]):
        junk.decompose()
    text = soup.get_text(separator="\n", strip=True)
    if not text.strip():
        return f"[EMPTY PAGE] Chromium rendered {url} but found no extractable text."
    if len(text) > max_chars:
        text = text[:max_chars] + f"\n\n...[TRUNCATED at {max_chars} chars]..."
    return text


async def shutdown_browser():
    """Close the shared browser at the end of a run."""
    global _playwright, _browser
    try:
        if _browser is not None:
            await _browser.close()
        if _playwright is not None:
            await _playwright.stop()
    except Exception:
        pass
    finally:
        _browser = None
        _playwright = None
