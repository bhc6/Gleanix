# -*- coding: utf-8 -*-
"""
Network layer for high-yield fetching.

Anti-bot defenses are treated as an obstacle to OVERCOME, not to avoid: this
module centralizes everything the fetch/render tiers need to get real bytes off
protected pages —

  - a pool of rotating, browser-realistic headers (UA + client hints + fetch
    metadata) so a request looks like a real Chrome tab, not `python-requests`;
  - optional rotating proxy injection (one gateway URL, provider-agnostic);
  - per-host polite pacing, so we don't self-trigger the very rate limits that
    get an IP blocked (EDGAR ~10 req/s, everything else spaced by default);
  - block / challenge detection (Cloudflare "Just a moment", Google /sorry,
    CAPTCHA walls, 403/429/503) so the caller knows to escalate a tier;
  - a heavy-artillery "unblocker API" tier that puts proxy rotation +
    Cloudflare bypass + CAPTCHA solving behind ONE endpoint, for the pages that
    plain HTTP and headless Chromium still can't crack.

Security note: none of this weakens the untrusted-content firewall. Fetched
bytes are still just text handed to the model behind boundary markers; proxies
and stealth change only HOW we obtain those bytes, never the trust boundary.
Everything is env-driven and degrades gracefully: with nothing configured, this
behaves like the old direct-fetch path (just with better headers and pacing).
"""
import asyncio
import random
import time
import urllib.parse

import requests

import config


# A small pool of real, current desktop UAs. Rotating these alone defeats the
# laziest "block anything that isn't a browser" filters.
_UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:127.0) Gecko/20100101 Firefox/127.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.4 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
]

_DEFAULT_UA = _UA_POOL[0]

# `requests` transparently decodes gzip/deflate, but Brotli ("br") ONLY if the
# `brotli`/`brotlicffi` package is installed. Advertising "br" without it makes
# servers return Brotli-compressed bytes that come back as garbage in
# resp.text. So advertise "br" only when we can actually decode it.
try:
    import brotli  # noqa: F401
    _BROTLI_OK = True
except Exception:
    try:
        import brotlicffi  # noqa: F401
        _BROTLI_OK = True
    except Exception:
        _BROTLI_OK = False
_ACCEPT_ENCODING = "gzip, deflate, br" if _BROTLI_OK else "gzip, deflate"


def host_of(url: str) -> str:
    try:
        return urllib.parse.urlparse(url).netloc.lower()
    except Exception:
        return ""


def pick_user_agent() -> str:
    if getattr(config, "UA_ROTATION", True):
        return random.choice(_UA_POOL)
    return _DEFAULT_UA


def build_headers(url: str = None, ua: str = None, extra: dict = None) -> dict:
    """Full browser-realistic header set. Adds Chrome client hints when the UA
    is Chrome, and swaps in the declared EDGAR contact UA for sec.gov (which
    403s bare/unknown agents)."""
    ua = ua or pick_user_agent()
    headers = {
        "User-Agent": ua,
        "Accept": ("text/html,application/xhtml+xml,application/xml;q=0.9,"
                   "image/avif,image/webp,image/apng,*/*;q=0.8"),
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": _ACCEPT_ENCODING,
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
        "Cache-Control": "max-age=0",
    }
    if "Chrome/" in ua and "Firefox/" not in ua:
        headers["sec-ch-ua"] = (
            '"Chromium";v="126", "Google Chrome";v="126", "Not.A/Brand";v="24"')
        headers["sec-ch-ua-mobile"] = "?0"
        platform = '"macOS"' if "Mac OS X" in ua else (
            '"Linux"' if "Linux" in ua else '"Windows"')
        headers["sec-ch-ua-platform"] = platform

    h = host_of(url or "")
    if h.endswith("sec.gov") and getattr(config, "EDGAR_USER_AGENT", ""):
        headers["User-Agent"] = config.EDGAR_USER_AGENT

    if extra:
        headers.update(extra)
    return headers


def proxies_for(url: str = None):
    """requests-style proxy dict, or None to go direct."""
    p = getattr(config, "PROXY_URL", "")
    if not p:
        return None
    return {"http": p, "https": p}


def playwright_proxy():
    """Playwright-style proxy dict parsed from config.PROXY_URL, or None."""
    p = getattr(config, "PROXY_URL", "")
    if not p:
        return None
    parsed = urllib.parse.urlparse(p)
    server = f"{parsed.scheme or 'http'}://{parsed.hostname}"
    if parsed.port:
        server += f":{parsed.port}"
    proxy = {"server": server}
    if parsed.username:
        proxy["username"] = urllib.parse.unquote(parsed.username)
    if parsed.password:
        proxy["password"] = urllib.parse.unquote(parsed.password)
    return proxy


# ------------------------------------------------------------------
# Per-host polite pacing — do not self-trigger a rate-limit block.
# ------------------------------------------------------------------
_host_last: dict = {}
_host_locks: dict = {}
_locks_guard = asyncio.Lock()


async def throttle(url: str):
    """Space out requests to the same host by config.DOMAIN_RATE_LIMITS (or the
    default). Serialized per-host so parallel researchers can't burst a site."""
    host = host_of(url)
    if not host:
        return
    delay = getattr(config, "DOMAIN_RATE_LIMITS", {}).get(
        host, getattr(config, "DEFAULT_DOMAIN_DELAY", 0.0))
    if delay <= 0:
        return
    async with _locks_guard:
        lock = _host_locks.get(host)
        if lock is None:
            lock = asyncio.Lock()
            _host_locks[host] = lock
    async with lock:
        wait = delay - (time.monotonic() - _host_last.get(host, 0.0))
        if wait > 0:
            await asyncio.sleep(wait)
        _host_last[host] = time.monotonic()


# ------------------------------------------------------------------
# Block / challenge detection.
# ------------------------------------------------------------------
_BLOCK_MARKERS = (
    "just a moment", "cf-browser-verification", "checking your browser",
    "attention required", "verify you are human", "verifying you are human",
    "unusual traffic", "/sorry/index", "captcha", "recaptcha", "hcaptcha",
    "px-captcha", "access denied", "request unsuccessful",
    "please enable javascript and cookies", "ddos protection by",
)


def looks_blocked(status_code: int, text: str) -> bool:
    """True if the response looks like an anti-bot wall rather than content."""
    if status_code in (401, 403, 407, 409, 429, 503):
        return True
    low = (text or "")[:4000].lower()
    return any(m in low for m in _BLOCK_MARKERS)


def is_block_marker(result: str) -> bool:
    """True if a fetch tier returned one of our failure sentinels."""
    return result.startswith(("[EMPTY PAGE]", "[ERROR]", "[BLOCKED]"))


# ------------------------------------------------------------------
# Heavy-artillery unblocker API tier.
# ------------------------------------------------------------------
def _provider_cred(mode: str) -> str:
    """Credential for one provider: an API key, or a proxy URL for proxy-style
    gateways. Empty string means 'not configured'."""
    if mode == "scraperapi":
        return getattr(config, "SCRAPERAPI_API_KEY", "")
    if mode == "zenrows":
        return getattr(config, "ZENROWS_API_KEY", "")
    if mode == "scrapingbee":
        return getattr(config, "SCRAPINGBEE_API_KEY", "")
    if mode in ("brightdata", "generic"):
        return getattr(config, "UNBLOCKER_PROXY", "") or getattr(config, "BRIGHTDATA_PROXY", "")
    return ""


def unblocker_chain() -> list:
    """Ordered list of (mode, cred) unblocker providers that are configured.
    The primary UNBLOCKER_MODE goes first; every OTHER provider that also has a
    credential is appended as failover — two independent providers (different
    proxy pools / CF engines) markedly raise the odds of cracking a page."""
    order = []
    primary = getattr(config, "UNBLOCKER_MODE", "")
    if primary:
        order.append(primary)
    for m in ("scraperapi", "zenrows", "scrapingbee", "brightdata"):
        if m not in order:
            order.append(m)
    chain = []
    seen = set()
    for m in order:
        cred = _provider_cred(m)
        if cred and m not in seen:
            chain.append((m, cred))
            seen.add(m)
    return chain


def unblocker_configured() -> bool:
    return bool(unblocker_chain())


def _fetch_one_provider(mode: str, cred: str, url: str, render: bool) -> str:
    """Fetch through ONE provider. Returns raw HTML or raises."""
    timeout = getattr(config, "UNBLOCKER_TIMEOUT", 90)
    js = "true" if render else "false"
    if mode == "scraperapi":
        r = requests.get("https://api.scraperapi.com/", params={
            "api_key": cred, "url": url, "render": js}, timeout=timeout)
    elif mode == "zenrows":
        # premium_proxy = ZenRows' anti-bot proxy pool (the old `antibot` param
        # is deprecated / trial-gated and 400s). js_render executes JavaScript.
        r = requests.get("https://api.zenrows.com/v1/", params={
            "apikey": cred, "url": url, "js_render": js, "premium_proxy": "true"},
            timeout=timeout)
    elif mode == "scrapingbee":
        r = requests.get("https://app.scrapingbee.com/api/v1/", params={
            "api_key": cred, "url": url, "render_js": js}, timeout=timeout)
    elif mode in ("brightdata", "generic"):
        # Web Unlocker / generic gateway behaves as a proxy, not a REST API.
        r = requests.get(url, proxies={"http": cred, "https": cred},
                         headers=build_headers(url), timeout=timeout,
                         verify=False)
    else:
        raise ValueError(f"Unknown unblocker provider: {mode!r}")
    r.raise_for_status()
    return r.text


def sync_unblocker_fetch(url: str, render: bool = True) -> str:
    """Fetch `url` through the unblocker chain, trying each configured provider
    in order until one returns real (non-challenge) HTML. Raises with a
    per-provider error trail if they all fail. Only call when
    unblocker_configured() is True. `render` asks providers to execute JS."""
    chain = unblocker_chain()
    if not chain:
        raise RuntimeError("no unblocker provider is configured")
    errors = []
    for mode, cred in chain:
        try:
            html = _fetch_one_provider(mode, cred, url, render)
        except Exception as e:
            errors.append(f"{mode}: {e}")
            continue
        if html and not looks_blocked(200, html):
            return html
        errors.append(f"{mode}: returned an empty/challenge page")
    raise RuntimeError("all unblockers failed → " + " | ".join(errors))


def probe_unblocker(url: str, render: bool = True) -> list:
    """Diagnostic: try EACH configured provider independently (no short-circuit)
    and report the outcome. Returns [(mode, ok, note), ...]. Used by the smoke
    test to show per-provider failover behavior — NOT used in the hot path."""
    out = []
    for mode, cred in unblocker_chain():
        try:
            html = _fetch_one_provider(mode, cred, url, render)
        except Exception as e:
            out.append((mode, False, f"error: {str(e)[:140]}"))
            continue
        if not html:
            out.append((mode, False, "empty response"))
        elif looks_blocked(200, html):
            out.append((mode, False, "challenge/blocked page returned"))
        else:
            out.append((mode, True, f"ok, {len(html)} bytes"))
    return out
