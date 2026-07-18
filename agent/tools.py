# -*- coding: utf-8 -*-
"""
Read-only research tools.

Design rules (security & honesty):
  - Research agents consume UNTRUSTED web content, so they get NO shell,
    NO file writing, NO network beyond search/fetch. Prompt injection in a
    scraped page must not be able to touch the host machine.
  - No mock/simulated data tools. A tool that cannot deliver real data
    returns an explicit error string instead of a plausible fabrication.
  - Anti-bot handling lives in agent/net.py (headers/proxy/unblocker tiers).
"""
import asyncio
import time

import requests
from bs4 import BeautifulSoup

import config
from agent import net

_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}

# Brave free tier is rate-limited; serialize calls with a minimum interval.
_brave_lock = asyncio.Lock()
_last_brave_call = 0.0


_FRESHNESS_MAP = {"day": "pd", "week": "pw", "month": "pm", "year": "py"}
_FRESHNESS_CODES = set(_FRESHNESS_MAP.values())  # pd|pw|pm|py — Brave's own values


def _normalize_freshness(freshness: str):
    """Accept both friendly words (day/week/month/year) and Brave's raw codes
    (pd/pw/pm/py). The director prompt tells the model to use pd/pw, so both
    must work or the recency filter silently vanishes on breaking-news queries."""
    if not freshness:
        return None
    f = str(freshness).strip().lower()
    if f in _FRESHNESS_MAP:
        return _FRESHNESS_MAP[f]
    if f in _FRESHNESS_CODES:
        return f
    return None


def _is_usable_search(text: str) -> bool:
    """A search result worth returning: not an error, not an empty-result note."""
    if not text:
        return False
    t = text.lstrip()
    return not (t.startswith("[ERROR]") or t.startswith("[NO RESULTS]")
                or t.startswith("[BLOCKED]"))


# ---------------- provider: AnySearch (primary) ----------------
def _sync_anysearch_search(query: str, max_results: int) -> str:
    """AnySearch general web search via its JSON-RPC 2.0 endpoint. Anonymous
    access works (lower limits); a key raises them. Returns AnySearch's own
    Markdown result block (title/URL/body per hit) — the researcher LLM reads
    URLs straight out of it, so no fragile re-parsing here."""
    headers = {
        "Content-Type": "application/json",
        "X-Anysearch-Client": config.ANYSEARCH_CLIENT_HEADER,
    }
    if config.ANYSEARCH_API_KEY:
        headers["Authorization"] = f"Bearer {config.ANYSEARCH_API_KEY}"
    payload = {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "search",
                   "arguments": {"query": query, "max_results": min(max_results, 10)}},
    }
    resp = requests.post(config.ANYSEARCH_ENDPOINT, json=payload,
                         headers=headers, timeout=config.ANYSEARCH_TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    if "error" in data:
        msg = data["error"].get("message", str(data["error"])) if isinstance(
            data["error"], dict) else str(data["error"])
        return f"[ERROR] AnySearch API error: {msg}"
    content = (data.get("result") or {}).get("content") or []
    for item in content:
        if isinstance(item, dict) and item.get("type") == "text":
            text = (item.get("text") or "").strip()
            return text or f"[NO RESULTS] Nothing found for query: {query}"
    return f"[NO RESULTS] Nothing found for query: {query}"


# ---------------- provider: Brave (fallback) ----------------
def _sync_brave_search(query: str, max_results: int, freshness: str = None) -> str:
    params = {"q": query, "count": max_results}
    fresh = _normalize_freshness(freshness)
    if fresh:
        params["freshness"] = fresh
    resp = requests.get(
        config.BRAVE_SEARCH_ENDPOINT,
        headers={
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
            "X-Subscription-Token": config.BRAVE_SEARCH_API_KEY,
        },
        params=params,
        timeout=15,
    )
    resp.raise_for_status()
    results = resp.json().get("web", {}).get("results", [])
    if not results:
        return f"[NO RESULTS] Nothing found for query: {query}"
    parts = []
    for r in results:
        parts.append(f"Title: {r.get('title')}\nURL: {r.get('url')}\nSnippet: {r.get('description')}")
    return "\n---\n".join(parts)


async def _anysearch_provider(query: str, max_results: int, freshness: str = None) -> str:
    # AnySearch has no freshness param; recency is expressed in the query text.
    try:
        return await asyncio.to_thread(_sync_anysearch_search, query, max_results)
    except Exception as e:
        return f"[ERROR] AnySearch failed: {e}"


async def _brave_provider(query: str, max_results: int, freshness: str = None) -> str:
    if not config.BRAVE_SEARCH_API_KEY:
        return "[ERROR] BRAVE_SEARCH_API_KEY is not set."
    global _last_brave_call
    async with _brave_lock:
        wait = config.BRAVE_SEARCH_DELAY - (time.monotonic() - _last_brave_call)
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            result = await asyncio.to_thread(_sync_brave_search, query, max_results, freshness)
        except Exception as e:
            result = f"[ERROR] Brave search failed: {e}"
        _last_brave_call = time.monotonic()
        return result


_SEARCH_PROVIDERS = {"anysearch": _anysearch_provider, "brave": _brave_provider}


async def web_search(query: str, max_results: int = None, freshness: str = None) -> str:
    """Web search over a provider chain (config.SEARCH_PROVIDER_ORDER, default
    AnySearch → Brave). Returns the first provider's usable results; on error or
    empty it falls through to the next. Returns title/URL/snippet-style blocks.
    freshness: day|week|month|year (or codes pd|pw|pm|py) — a recency window
    (honored by Brave; AnySearch expresses recency in the query text)."""
    max_results = max_results or config.BRAVE_RESULTS_PER_QUERY
    order = [p for p in config.SEARCH_PROVIDER_ORDER if p in _SEARCH_PROVIDERS]
    if not order:
        order = ["anysearch", "brave"]
    errors = []
    for name in order:
        result = await _SEARCH_PROVIDERS[name](query, max_results, freshness)
        if _is_usable_search(result):
            # Tag which provider answered only when a fallback was needed, so the
            # main line stays clean but a degraded run is diagnosable.
            return result if name == order[0] else f"[via {name}]\n{result}"
        errors.append(f"{name}: {result[:100]}")
    return "[ERROR] All search providers failed or returned nothing — " + " | ".join(errors)


def _extract_pdf_text(data: bytes, max_chars: int) -> str:
    """Extract text from in-memory PDF bytes (papers, filings, whitepapers)."""
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return "[ERROR] PDF source, but PyMuPDF is not installed (pip install PyMuPDF)."
    try:
        doc = fitz.open(stream=data, filetype="pdf")
        try:
            text = "\n".join(page.get_text() for page in doc)
        finally:
            doc.close()
    except Exception as e:
        return f"[ERROR] Failed to parse PDF: {e}"
    if not text.strip():
        return "[EMPTY PAGE] PDF contains no extractable text (likely scanned images)."
    if len(text) > max_chars:
        text = text[:max_chars] + f"\n\n...[TRUNCATED at {max_chars} chars]..."
    return f"[PDF DOCUMENT]\n{text}"


def _html_to_text(html: str, max_chars: int) -> str:
    """Strip chrome/junk and return readable text (shared by every fetch tier)."""
    soup = BeautifulSoup(html, "html.parser")
    for junk in soup(["script", "style", "nav", "footer", "header", "aside", "noscript"]):
        junk.decompose()
    text = soup.get_text(separator="\n", strip=True)
    if not text.strip():
        return ("[EMPTY PAGE] No extractable text. The page is likely rendered by "
                "JavaScript, which this fetcher does not execute.")
    if len(text) > max_chars:
        text = text[:max_chars] + f"\n\n...[TRUNCATED at {max_chars} chars]..."
    return text


def _sync_fetch_page(url: str, max_chars: int) -> str:
    """Plain-HTTP tier: rotating browser headers + optional proxy + retry with
    backoff + anti-bot detection. Returns text, or a sentinel:
      [BLOCKED]   — an anti-bot/challenge wall (caller should escalate a tier)
      [EMPTY PAGE]— reached the page but no text (likely JS-rendered)
      [ERROR]     — hard failure
    """
    last_err = None
    attempts = max(1, getattr(config, "FETCH_MAX_ATTEMPTS", 3))
    for attempt in range(attempts):
        try:
            resp = requests.get(
                url,
                headers=net.build_headers(url),
                proxies=net.proxies_for(url),
                timeout=config.FETCH_TIMEOUT,
            )
        except Exception as e:
            last_err = e
            time.sleep(min(2 ** attempt, 8))
            continue

        # Anti-bot wall? Back off and retry with a fresh UA/proxy pick; only
        # give up (→ escalate) once retries are exhausted.
        if net.looks_blocked(resp.status_code, resp.text):
            last_err = f"anti-bot response HTTP {resp.status_code}"
            if attempt < attempts - 1:
                time.sleep(min(2 ** attempt, 8))
                continue
            return (f"[BLOCKED] {url} returned an anti-bot/challenge response "
                    f"(HTTP {resp.status_code}).")

        try:
            resp.raise_for_status()
        except Exception as e:
            last_err = e
            # A non-block 4xx won't fix itself on retry; stop hammering.
            if 400 <= resp.status_code < 500 and resp.status_code not in (408, 429):
                return f"[ERROR] Failed to fetch {url}: {e}"
            time.sleep(min(2 ** attempt, 8))
            continue

        content_type = resp.headers.get("Content-Type", "").lower()
        if "pdf" in content_type or url.lower().split("?")[0].endswith(".pdf"):
            return _extract_pdf_text(resp.content, max_chars)
        if "html" not in content_type and "text" not in content_type:
            return f"[ERROR] URL returned non-text content ({content_type}). Cannot extract text."
        return _html_to_text(resp.text, max_chars)

    return f"[ERROR] Failed to fetch {url}: {last_err}"


# Shared fetch cache: parallel researchers hit the same pages, and the
# verifier later re-reads what a researcher cited. One snapshot per URL per
# TTL means (a) no duplicate cost/latency across blind-parallel subagents,
# (b) verification runs against the SAME content the researcher saw.
_fetch_cache: dict = {}   # url -> (monotonic_ts, text)
_fetch_cache_lock = asyncio.Lock()


def _sync_unblocker_page(url: str, max_chars: int) -> str:
    """Heavy-artillery tier: fetch via the configured unblocker API, then run
    the same PDF/HTML extraction. Returns text or an [ERROR]/[EMPTY PAGE]."""
    try:
        html = net.sync_unblocker_fetch(url, render=True)
    except Exception as e:
        return f"[ERROR] Unblocker fetch failed for {url}: {e}"
    if url.lower().split("?")[0].endswith(".pdf"):
        # unblocker returns text; can't re-parse as PDF bytes reliably, so just
        # return whatever text came back.
        return html[:max_chars] if html else "[EMPTY PAGE] Unblocker returned nothing."
    return _html_to_text(html, max_chars)


async def fetch_page(url: str, max_chars: int = None) -> str:
    """Fetch a page's visible text, escalating through anti-bot tiers until one
    works, then stopping:
      1. plain HTTP  (rotating headers + proxy + retry)
      2. headless Chromium  (stealth + proxy + fingerprint randomization)
      3. unblocker API  (proxy rotation + Cloudflare + CAPTCHA, if configured)
    Hosts in config.UNBLOCKER_FORCE_HOSTS skip straight to tier 3. Successful
    results are cached per-run so parallel subagents and the verifier share one
    snapshot."""
    max_chars = max_chars or config.FETCH_MAX_CHARS

    async with _fetch_cache_lock:
        hit = _fetch_cache.get(url)
        if hit and time.monotonic() - hit[0] < config.FETCH_CACHE_TTL:
            return hit[1][:max_chars]

    host = net.host_of(url)
    force_unblock = host in config.UNBLOCKER_FORCE_HOSTS and net.unblocker_configured()

    if force_unblock:
        result = await asyncio.to_thread(_sync_unblocker_page, url, max_chars)
        if not net.is_block_marker(result):
            result = f"[VIA UNBLOCKER]\n{result}"
    else:
        # Tier 1: plain HTTP.
        await net.throttle(url)
        try:
            result = await asyncio.to_thread(_sync_fetch_page, url, max_chars)
        except Exception as e:
            result = f"[ERROR] Failed to fetch {url}: {e}"

        # Tier 2: headless Chromium (JS render + stealth) on empty/blocked/error.
        if net.is_block_marker(result) and config.BROWSER_ENABLED:
            from agent.browser import render_page
            rendered = await render_page(url, max_chars=max_chars)
            if not net.is_block_marker(rendered):
                result = f"[RENDERED VIA CHROMIUM]\n{rendered}"
            else:
                result = f"{result}\n[Chromium fallback also failed: {rendered[:200]}]"

        # Tier 3: unblocker API — last resort for the pages nothing else cracks.
        if net.is_block_marker(result) and net.unblocker_configured():
            unblocked = await asyncio.to_thread(_sync_unblocker_page, url, max_chars)
            if not net.is_block_marker(unblocked):
                result = f"[VIA UNBLOCKER]\n{unblocked}"
            else:
                result = f"{result}\n[Unblocker tier also failed: {unblocked[:200]}]"

    if not net.is_block_marker(result):
        async with _fetch_cache_lock:
            if len(_fetch_cache) >= config.FETCH_CACHE_MAX:
                oldest = min(_fetch_cache, key=lambda k: _fetch_cache[k][0])
                _fetch_cache.pop(oldest, None)
            _fetch_cache[url] = (time.monotonic(), result)
    return result


def _sync_fetch_tweet(tweet_url: str) -> str:
    """Fetch a single public tweet via Twitter's oEmbed endpoint (no auth,
    no API tier required). Returns author + verbatim text."""
    resp = requests.get(
        "https://publish.twitter.com/oembed",
        params={"url": tweet_url, "omit_script": "1", "dnt": "1"},
        headers=_BROWSER_HEADERS, timeout=15,
    )
    if resp.status_code == 404:
        return f"[ERROR] Tweet not found (deleted, private, or bad URL): {tweet_url}"
    resp.raise_for_status()
    data = resp.json()
    soup = BeautifulSoup(data.get("html", ""), "html.parser")
    text = soup.get_text(separator=" ", strip=True)
    author = data.get("author_name", "?")
    author_url = data.get("author_url", "")
    if not text:
        return f"[ERROR] oEmbed returned no text for {tweet_url}"
    return (f"[TWEET first-hand via oEmbed]\nAuthor: {author} ({author_url})\n"
            f"URL: {tweet_url}\nText: {text}")


async def fetch_tweet(tweet_url: str) -> str:
    """First-hand single-tweet fetch; works regardless of X API tier."""
    try:
        return await asyncio.to_thread(_sync_fetch_tweet, tweet_url)
    except Exception as e:
        return f"[ERROR] Failed to fetch tweet {tweet_url}: {e}"


async def browse_page(url: str, max_chars: int = None) -> str:
    """Force full Chromium rendering (JS executed) for a URL."""
    if not config.BROWSER_ENABLED:
        return "[ERROR] Browser rendering is disabled (config.BROWSER_ENABLED = False)."
    from agent.browser import render_page
    return await render_page(url, max_chars=max_chars or config.FETCH_MAX_CHARS)


def _sync_read_document(filepath: str) -> str:
    import os
    if not os.path.exists(filepath):
        return f"[ERROR] File {filepath} does not exist."
    ext = os.path.splitext(filepath)[1].lower()
    text = ""
    if ext == ".pdf":
        try:
            import fitz  # PyMuPDF
        except ImportError:
            return "[ERROR] PyMuPDF (fitz) is not installed. Cannot read PDF."
        doc = fitz.open(filepath)
        try:
            for page in doc:
                text += page.get_text() + "\n"
        finally:
            doc.close()
    elif ext == ".docx":
        try:
            import docx
        except ImportError:
            return "[ERROR] python-docx is not installed. Cannot read DOCX."
        for para in docx.Document(filepath).paragraphs:
            text += para.text + "\n"
    else:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
    max_chars = 200_000
    if len(text) > max_chars:
        text = text[:max_chars] + f"\n\n...[TRUNCATED: exceeds {max_chars} chars]..."
    return text


async def read_document(filepath: str) -> str:
    """Read a local PDF/DOCX/text document (read-only)."""
    try:
        return await asyncio.to_thread(_sync_read_document, filepath)
    except Exception as e:
        return f"[ERROR] Failed to read document {filepath}: {e}"


# ============================================================
# Tool registry (OpenAI tool-call schema + dispatch)
# ============================================================
class ToolRegistry:
    """Named async tools with OpenAI function-calling schemas.

    Base registry holds the built-in read-only tools; MCP servers
    (agent/mcp_tools.py) can register additional tools at runtime.
    """

    def __init__(self):
        self._tools = {}  # name -> {"schema": dict, "handler": async fn}

    def register(self, name: str, schema: dict, handler):
        self._tools[name] = {"schema": schema, "handler": handler}

    def get_schemas(self) -> list:
        return [t["schema"] for t in self._tools.values()]

    def __len__(self):
        return len(self._tools)

    async def execute(self, name: str, args: dict) -> str:
        tool = self._tools.get(name)
        if tool is None:
            return f"[ERROR] Unknown tool: {name}"
        try:
            return await tool["handler"](**args)
        except TypeError as e:
            return f"[ERROR] Bad arguments for {name}: {e}"
        except Exception as e:
            return f"[ERROR] Tool {name} failed: {e}"


def build_default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register("web_search", {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": (
                "Search the web for real-time information. Returns title, URL and "
                "snippet for each result. For people/entities with common names, "
                "always add disambiguating terms (affiliation, domain, project)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "The search query."},
                    "max_results": {"type": "integer", "description": "Max results (default 6)."},
                    "freshness": {"type": "string",
                                  "enum": ["day", "week", "month", "year", "pd", "pw", "pm", "py"],
                                  "description": "Restrict results to this recency window "
                                                 "(day/week/month/year, or Brave codes pd/pw/pm/py). "
                                                 "USE THIS whenever the question involves "
                                                 "'latest/recent/最新' or a live/ongoing event — "
                                                 "it filters out stale years at the source."},
                },
                "required": ["query"],
            },
        },
    }, web_search)
    registry.register("fetch_page", {
        "type": "function",
        "function": {
            "name": "fetch_page",
            "description": (
                "Fetch a URL and return its text. Handles HTML pages AND PDF documents "
                "(papers, filings, whitepapers). JS-heavy pages automatically fall back "
                "to Chromium rendering."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "The URL to fetch."},
                },
                "required": ["url"],
            },
        },
    }, fetch_page)
    registry.register("browse_page", {
        "type": "function",
        "function": {
            "name": "browse_page",
            "description": (
                "Render a URL in a real headless Chromium browser (JavaScript executed) "
                "and return the visible text. Use for SPAs, dashboards, social threads, "
                "or whenever fetch_page returns empty/blocked content — this is the "
                "first-hand view of the page."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "The URL to render."},
                },
                "required": ["url"],
            },
        },
    }, browse_page)
    registry.register("fetch_tweet", {
        "type": "function",
        "function": {
            "name": "fetch_tweet",
            "description": (
                "Fetch ONE public tweet/X post first-hand (verbatim text + author) via "
                "Twitter's public oEmbed endpoint — works even when X API search is "
                "permission-blocked. Workflow for X sentiment: web_search with "
                "'site:x.com <topic>' to harvest tweet URLs, then fetch_tweet each URL."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "tweet_url": {"type": "string",
                                  "description": "Full tweet URL, e.g. https://x.com/user/status/123..."},
                },
                "required": ["tweet_url"],
            },
        },
    }, fetch_tweet)
    return registry
