# -*- coding: utf-8 -*-
"""
Gleanix - Global Configuration (Deep Search 7.0)

All tunables live here. Secrets come from .env / environment variables.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).parent.resolve()
load_dotenv(PROJECT_ROOT / ".env")

# ============================================================
# Paths
# ============================================================
DATA_DIR = PROJECT_ROOT / "data"
WORKSPACES_DIR = PROJECT_ROOT / "workspaces"
DB_PATH = DATA_DIR / "deep_search.db"

DATA_DIR.mkdir(exist_ok=True)
WORKSPACES_DIR.mkdir(exist_ok=True)

# ============================================================
# LLM (OpenRouter-compatible; base URL is honored everywhere)
# ============================================================
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_API_BASE = os.environ.get("LLM_API_BASE", "https://openrouter.ai/api/v1")

# Orchestration-level reasoning (planning, synthesis, QA)
LLM_MODEL = os.environ.get("LLM_MODEL", "deepseek/deepseek-v4-pro")
# Research subagents (cheap, high-volume tool calling)
LLM_RESEARCH_MODEL = os.environ.get("LLM_RESEARCH_MODEL", "deepseek/deepseek-chat")
# Fallback when the primary model keeps failing
LLM_FALLBACK_MODEL = os.environ.get("LLM_FALLBACK_MODEL", "deepseek/deepseek-chat")
# Vision model for chart/diagram/screenshot analysis (DeepSeek has no vision;
# pick any vision-capable model on your gateway)
VISION_MODEL = os.environ.get("VISION_MODEL", "google/gemini-2.5-flash")
VISION_MAX_TOKENS = 1500

LLM_TIMEOUT = 180            # seconds per LLM HTTP call
LLM_MAX_ATTEMPTS = 5         # retries per LLM call (with backoff)
LLM_CONCURRENCY = 8          # max simultaneous in-flight LLM calls
# Structured (json_mode) calls get a generous output cap: reasoning models
# (MiniMax-M3, DeepSeek-R1, …) burn output tokens on a <think> stream before
# the JSON, and too small a cap truncates mid-think into unparseable content.
JSON_MODE_MAX_TOKENS = int(os.environ.get("GLEANIX_JSON_MODE_MAX_TOKENS", 16000))

# ============================================================
# Cost guardrails
# ============================================================
# Hard cap on total tokens per run (prompt + completion, all calls).
# 0 (or any value <= 0) means NO CAP: the engine runs until it delivers,
# never aborting on spend. Set GLEANIX_TOKEN_BUDGET to a positive number to
# re-impose a ceiling (e.g. 1500000).
TOKEN_BUDGET = int(os.environ.get("GLEANIX_TOKEN_BUDGET", 0))
# The director loop may spend up to this fraction of the budget; the rest is
# reserved so the challenge round and final delivery can always finish.
LOOP_BUDGET_FRACTION = 0.85

MAX_TURNS_PER_TASK = 12      # ReAct turns per research subagent task

# ============================================================
# Director loop (Investigation Loop Engine)
# ============================================================
DIRECTOR_MAX_TURNS = 40      # director decision turns before forced delivery
DIRECTOR_EXTRA_TURNS = 8     # extra turns granted per challenge round
INVESTIGATE_MAX_PARALLEL = 6 # max parallel researchers per investigate() call
# Hard wall-clock cap per researcher task. investigate() waits for its whole
# batch, so ONE stuck researcher (slow site, retry loops) would otherwise stall
# the director's main line indefinitely — adaptivity depends on waves ending.
RESEARCH_TASK_TIMEOUT = 600  # seconds
CHALLENGE_ROUNDS = 1         # adversarial audit rounds on the deliverable
CALC_TIMEOUT = 60            # seconds per calculate() python execution

# Context hygiene: the director's main-line context is the most expensive
# asset in the system. Old tool observations get compacted to stubs once the
# transcript exceeds the soft limit — full text always survives in SQLite.
DIRECTOR_CONTEXT_SOFT_CHARS = 150_000  # ~50k tokens transcript budget
DIRECTOR_KEEP_RECENT_MSGS = 12         # never compact the newest N messages
INVESTIGATE_OBS_CHARS = 4000           # findings chars per question entering director context
# North-star staleness: if this many new evidence rows accumulate since the
# running answer/map was last updated, the state board shows a passive nudge to
# re-check update_answer (never blocks the loop).
NORTH_STAR_STALE_EVIDENCE = 8
# North-star MAINTAINER (⑦ metacognitive governor): a cheap, gated, escalating
# background refresh that keeps the thesis from silently going stale WITHOUT the
# Director having to remember. Runs on the cheap research model over a compact
# ledger digest in a disposable context (never pollutes the main line), and only
# when the north star is stale. Escalation:
#   stale >= 1× NORTH_STAR_STALE_EVIDENCE -> PROPOSE (nudge; Director owns write)
#   stale >= 2× NORTH_STAR_STALE_EVIDENCE -> AUTO refresh (source=auto, override-able)
NORTH_STAR_MAINTAIN = True
NORTH_STAR_MAINTAIN_EVERY_TURNS = 3   # rate limit: at most one maintainer pass per N turns

# ============================================================
# MCP tool sources (optional)
# ============================================================
# If mcp_servers.json exists, every tool exposed by the listed MCP servers is
# loaded into the research tool registry (namespaced as <server>__<tool>).
MCP_SERVERS_FILE = PROJECT_ROOT / "mcp_servers.json"
MCP_CALL_TIMEOUT = 120       # seconds per MCP tool call

# ============================================================
# Web search — provider chain (primary → fallback)
# ============================================================
# web_search tries providers in SEARCH_PROVIDER_ORDER and returns the first
# with usable results; if the primary errors or comes back empty it falls
# through to the next. Both are optional/independent — with neither key set,
# AnySearch still works anonymously (lower rate limits).
SEARCH_PROVIDER_ORDER = [
    p.strip().lower()
    for p in os.environ.get("GLEANIX_SEARCH_ORDER", "anysearch,brave").split(",")
    if p.strip()
]

# --- AnySearch (primary): unified real-time search, JSON-RPC 2.0. Anonymous
# access allowed; a key raises rate limits. Rich snippets (title/URL/body). ---
ANYSEARCH_API_KEY = os.environ.get("ANYSEARCH_API_KEY", "").strip()
ANYSEARCH_ENDPOINT = os.environ.get(
    "ANYSEARCH_ENDPOINT", "https://api.anysearch.com/mcp").strip()
ANYSEARCH_CLIENT_HEADER = "skill/2.1.0"   # X-Anysearch-Client (access mode + spec ver)
ANYSEARCH_TIMEOUT = 30

# --- Brave (fallback): free tier ~1 req/s, so calls are serialized. ---
BRAVE_SEARCH_API_KEY = os.environ.get("BRAVE_SEARCH_API_KEY")
BRAVE_SEARCH_ENDPOINT = "https://api.search.brave.com/res/v1/web/search"
BRAVE_SEARCH_DELAY = 1.05    # min seconds between Brave calls (free-tier 1 req/s)
BRAVE_RESULTS_PER_QUERY = 6

# ============================================================
# Headless Chromium (Playwright) — first-hand JS-rendered content
# ============================================================
BROWSER_ENABLED = True       # auto-fallback to Chromium when plain fetch sees nothing
BROWSER_CONCURRENCY = 3      # simultaneous Chromium page loads
BROWSER_TIMEOUT = 30         # seconds per page navigation
BROWSER_SETTLE_MS = 2500     # extra wait for SPA hydration after DOMContentLoaded

# ============================================================
# Anti-bot / high-yield fetching (see agent/net.py)
# Goal: overcome anti-bot walls to get real, high-quality data. Everything here
# is env-driven and degrades gracefully — with nothing set, fetching still works
# (just rotating headers + polite pacing, no proxy/unblocker).
# ============================================================
# Rotate desktop User-Agents on the plain-HTTP and Chromium tiers.
UA_ROTATION = True
# Apply playwright-stealth to the Chromium tier (masks headless fingerprints).
STEALTH_ENABLED = True

# Rotating proxy for BOTH plain HTTP and Chromium. One gateway URL, e.g.
#   http://user:pass@gate.provider.com:7000     (rotating residential gateway)
# Leave blank to fetch from the local IP.
PROXY_URL = os.environ.get("GLEANIX_PROXY_URL", "").strip()

# Heavy-artillery tier: all-in-one unblocker API (proxy rotation + Cloudflare
# bypass + CAPTCHA solving behind one endpoint). Used only when plain + Chromium
# are still blocked (or for UNBLOCKER_FORCE_HOSTS below).
#   MODE: scraperapi | zenrows | scrapingbee | brightdata | generic
UNBLOCKER_MODE = os.environ.get("GLEANIX_UNBLOCKER_MODE", "scraperapi").strip().lower()
UNBLOCKER_API_KEY = os.environ.get("GLEANIX_UNBLOCKER_API_KEY", "").strip()
# For brightdata/generic (proxy-style unblocker): http://user:pass@host:port
UNBLOCKER_PROXY = os.environ.get("GLEANIX_UNBLOCKER_PROXY", "").strip()
UNBLOCKER_TIMEOUT = int(os.environ.get("GLEANIX_UNBLOCKER_TIMEOUT", 90))

# Per-provider credentials. ANY that are set join the failover chain (primary
# UNBLOCKER_MODE first, then the rest) — run two independent unblockers and the
# second one takes over when the first can't crack a page. UNBLOCKER_API_KEY is
# treated as the credential for whichever provider UNBLOCKER_MODE names.
SCRAPERAPI_API_KEY = (os.environ.get("GLEANIX_SCRAPERAPI_KEY", "").strip()
                      or (UNBLOCKER_API_KEY if UNBLOCKER_MODE == "scraperapi" else ""))
ZENROWS_API_KEY = (os.environ.get("ZENROWS_API_KEY", "").strip()
                   or (UNBLOCKER_API_KEY if UNBLOCKER_MODE == "zenrows" else ""))
SCRAPINGBEE_API_KEY = (os.environ.get("SCRAPINGBEE_API_KEY", "").strip()
                       or (UNBLOCKER_API_KEY if UNBLOCKER_MODE == "scrapingbee" else ""))
BRIGHTDATA_PROXY = (os.environ.get("GLEANIX_BRIGHTDATA_PROXY", "").strip()
                    or (UNBLOCKER_PROXY if UNBLOCKER_MODE in ("brightdata", "generic") else ""))
# Skip straight to the unblocker for these hosts (comma-separated in env) —
# for sites known to always challenge (heavy Cloudflare/WAF, Google SERP…).
UNBLOCKER_FORCE_HOSTS = [
    h.strip().lower()
    for h in os.environ.get("GLEANIX_UNBLOCKER_FORCE_HOSTS", "").split(",")
    if h.strip()
]

# Polite pacing so we never self-DoS a host into blocking us.
DEFAULT_DOMAIN_DELAY = 1.0    # min seconds between requests to the same host
DOMAIN_RATE_LIMITS = {        # host -> min seconds between requests (override)
    "www.sec.gov": 0.12,      # EDGAR fair-access is ~10 req/s
    "efts.sec.gov": 0.12,
    "data.sec.gov": 0.12,
}
# EDGAR 403s requests without a declared User-Agent. Set a real contact string.
EDGAR_USER_AGENT = os.environ.get(
    "GLEANIX_EDGAR_UA", "Gleanix Research contact@gleanix.local").strip()

# ============================================================
# Page fetching / citation verification
# ============================================================
FETCH_TIMEOUT = 20           # seconds per page fetch
FETCH_MAX_ATTEMPTS = 3       # plain-HTTP retries (backoff) before escalating tier
FETCH_CACHE_TTL = 900        # seconds; parallel researchers + verifier share one snapshot
FETCH_CACHE_MAX = 300        # max cached pages per run (oldest evicted)
FETCH_MAX_CHARS = 8000       # chars of page text returned to the model
VERIFY_SAMPLE_SIZE = 16      # max distinct source URLs actually re-fetched per verify pass
VERIFY_PAGE_CHARS = 6000     # chars of page text shown to the verifier model
VERIFY_CONCURRENCY = 4       # URLs verified in parallel

# ============================================================
# Live investigation board
# ============================================================
BOARD_ENABLED = True         # auto-start the local board with each run
BOARD_PORT = 8765            # tries upward if occupied
# Optional mid-run human steering: the board gains an input box that queues
# messages for the director, which reads them at the start of its next turn.
# Fully passive — if you never type anything, the run is unaffected.
STEERING_ENABLED = True

# ============================================================
# Challenger (adversarial audit)
# ============================================================
# The auditor can't read an unbounded ledger, so we bound what enters its
# context — but by PRIORITY, not chronology: rows the deliverable cites and
# danger-flagged rows are ALWAYS included; the rest fill newest→oldest. This
# stops large investigations from hiding load-bearing evidence from the audit.
CHALLENGER_EVIDENCE_CAP = 160        # target size of the evidence view
CHALLENGER_EVIDENCE_HARD_MAX = 400   # absolute ceiling (protect auditor context)

# ============================================================
# QA thresholds
# ============================================================
QA_PASS_TOTAL = 75           # out of 100
QA_PASS_MIN_DIMENSION = 12   # out of 20
