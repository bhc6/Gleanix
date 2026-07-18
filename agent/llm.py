# -*- coding: utf-8 -*-
"""
Single LLM client for the whole system.

- Honors config.LLM_API_BASE (no hardcoded provider URLs anywhere else).
- Retries with exponential backoff; falls back to LLM_FALLBACK_MODEL after
  repeated failures of the requested model.
- Tracks token usage against a per-run TokenBudget and raises
  BudgetExceededError once the ceiling is hit, so the orchestrator can
  degrade gracefully instead of burning money forever.
"""
import asyncio
import ast
import json
import random
import re
import threading

import config
from agent.exceptions import BudgetExceededError
from agent.http_client import get_session

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_THINK_OPEN_RE = re.compile(r"<think>.*$", re.DOTALL | re.IGNORECASE)


def strip_reasoning(text: str) -> str:
    """Remove chain-of-thought <think>…</think> blocks that reasoning models
    (e.g. MiniMax-M3, DeepSeek-R1) inline into `content`. Handles a trailing
    UNCLOSED <think> too (a reasoning stream truncated before the answer):
    those leave nothing usable, so we drop them and let the caller retry.
    This keeps JSON parsing and the Director's main-line context clean no
    matter which provider/model is configured."""
    if not text or "<think" not in text.lower():
        return text
    text = _THINK_RE.sub("", text)
    text = _THINK_OPEN_RE.sub("", text)
    return text.strip()


class TokenBudget:
    """Thread-safe token accounting with a phase ceiling.

    `limit` is the hard cap for the run. `ceiling` can be set lower during
    the research phase so that verification/synthesis/QA always have
    headroom left to finish.

    UNLIMITED: a `limit <= 0` means no hard cap at all. `check()` never
    raises, `remaining` reports effectively infinite, and phase ceilings are
    no-ops — so every downstream guardrail that keys off remaining/ceiling
    behaves correctly instead of misreading 0 as 'out of budget'.
    """

    _UNBOUNDED = 1 << 62  # sentinel "remaining" when uncapped

    def __init__(self, limit: int):
        self.limit = int(limit)
        self.ceiling = int(limit)
        self.used = 0
        self._lock = threading.Lock()

    @property
    def unlimited(self) -> bool:
        return self.limit <= 0

    def set_ceiling(self, ceiling: int):
        with self._lock:
            if self.limit <= 0:
                return  # uncapped run: no phase ceiling to set
            self.ceiling = min(int(ceiling), self.limit)

    def lift_ceiling(self):
        """Restore the ceiling to the full hard limit."""
        with self._lock:
            self.ceiling = self.limit

    def add(self, tokens: int):
        with self._lock:
            self.used += int(tokens or 0)

    def check(self):
        with self._lock:
            if self.limit > 0 and self.used >= self.ceiling:
                raise BudgetExceededError(self.used, self.ceiling)

    @property
    def remaining(self) -> int:
        if self.limit <= 0:
            return self._UNBOUNDED  # uncapped: never report "out of budget"
        return max(0, self.limit - self.used)


def parse_json_loose(text: str):
    """Parse JSON that may be wrapped in markdown fences or prose.

    May return a dict OR a list (a model can emit a top-level array). Callers
    that require a dict should use LLMClient.chat_json, which coerces."""
    if not text:
        raise ValueError("Empty LLM response, cannot parse JSON.")
    stripped = strip_reasoning(text).strip()
    # Strip ```json ... ``` fences
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[-1]
        if stripped.rstrip().endswith("```"):
            stripped = stripped.rstrip()[:-3]
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass
    # Structured fallback FIRST (before the greedy char scan): some models
    # (e.g. MiniMax-M3) emit a PYTHON dict/list repr, not JSON — single quotes,
    # True/False/None — and often wrap it in prose or tack on an EXTRA closing
    # brace ("...}}"). We take the whole string, then the FIRST BALANCED {...} /
    # [...] slice (quote-aware, so brackets inside strings don't count and any
    # trailing junk/extra bracket after depth hits 0 is dropped), and try BOTH
    # json.loads and ast.literal_eval on each. literal_eval is safe (literals
    # only, never executes code). This runs before the raw_decode scan below,
    # which would otherwise grab a spurious INNER fragment (e.g. an empty
    # "seed_hypotheses": [] list) out of a repr whose outer object it can't read.
    for candidate in _literal_candidates(stripped):
        for parser in (json.loads, ast.literal_eval):
            try:
                obj = parser(candidate)
                if isinstance(obj, (dict, list)):
                    return obj
            except (ValueError, SyntaxError):
                continue
    # Greedy scan: first substring that raw_decodes as valid JSON (handles
    # leading prose/BOM before an otherwise-clean JSON object).
    decoder = json.JSONDecoder()
    for i, ch in enumerate(stripped):
        if ch in "{[":
            try:
                obj, _ = decoder.raw_decode(stripped[i:])
                return obj
            except json.JSONDecodeError:
                continue
    # Last resort: the output was TRUNCATED (reasoning models can spend the
    # token budget before finishing the JSON, or a gateway caps output), so the
    # object never closed. Repair by closing the open string/brackets and salvage
    # whatever complete fields exist — a truncated interview message is still
    # usable, and a partial ledger beats a hard crash.
    repaired = _repair_truncated_json(stripped)
    if repaired is not None:
        return repaired
    raise ValueError(
        f"Could not extract JSON from LLM response (len={len(text)}): "
        f"head={text[:160]!r} … tail={text[-80:]!r}")


def _repair_truncated_json(s: str):
    """Best-effort close of a truncated JSON object/array. Walks from the first
    bracket tracking string state + a bracket stack; at EOF closes an open
    string and any unclosed brackets, drops a dangling trailing comma / key
    with no value, then tries json.loads. Returns the object or None."""
    start = min((p for p in (s.find("{"), s.find("[")) if p >= 0), default=-1)
    if start < 0:
        return None
    buf = s[start:]
    out, stack, in_str, esc = [], [], False, False
    for ch in buf:
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
            out.append(ch)
        elif ch in "}]":
            if stack:
                stack.pop()
            out.append(ch)
        else:
            out.append(ch)
    if in_str:
        out.append('"')  # close the dangling string
    tail = "".join(out).rstrip()
    # Drop a dangling `, "key": value`-in-progress: trim back to the last
    # complete token boundary (a closed string, digit, or bracket) then a comma.
    tail = re.sub(r",\s*\"[^\"]*\"\s*:?\s*$", "", tail)   # trailing incomplete key/pair
    tail = re.sub(r",\s*$", "", tail)                      # trailing comma
    while stack:
        tail += stack.pop()
    for candidate in (tail, tail + '"'):
        try:
            obj = json.loads(candidate)
            if isinstance(obj, (dict, list)):
                return obj
        except json.JSONDecodeError:
            continue
    return None


def _balanced_slice(s: str):
    """Return the first BALANCED {...} or [...] substring, or None (quote-aware).

    Walks from the first bracket tracking string state (both ' and " — Python
    reprs use single quotes) and a bracket-depth stack; returns the slice the
    instant depth returns to 0. This drops any trailing prose OR an extra
    stray closing bracket the model tacked on (the '...}}' case), and ignores
    brackets that live inside string values."""
    # Prefer an object start '{' over a stray earlier '[' (e.g. a prose "[1]"
    # citation before the real object); only start from '[' if there is no '{'.
    brace, brack = s.find("{"), s.find("[")
    start = brace if brace >= 0 else brack
    if start < 0:
        return None
    stack, in_str, quote, esc = [], False, "", False
    for i in range(start, len(s)):
        ch = s[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == quote:
                in_str = False
            continue
        if ch in "\"'":
            in_str, quote = True, ch
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]":
            if stack:
                stack.pop()
            if not stack:
                return s[start:i + 1]
    return None  # never balanced (truncated) — repair path handles that


def _literal_candidates(s: str):
    """Yield substrings to parse: the whole string, then the first BALANCED
    {...}/[...] slice (a repr wrapped in prose, or with a stray extra bracket)."""
    yield s
    bal = _balanced_slice(s)
    if bal is not None:
        yield bal


def estimate_tokens(messages: list, completion: str = "") -> int:
    """Conservative token estimate for when a provider omits `usage`.

    Cross-model safety: the whole cost-guardrail / phase-ceiling / forced-
    delivery machinery keys off budget.used. If a model or gateway returns no
    usage block and we counted 0, the budget would never advance and every
    guardrail would silently fail — a run could burn far past its cap. So we
    approximate instead. ~3 chars/token is deliberately AGGRESSIVE (real ratios
    are ~4 for English, higher for CJK) so we over-count rather than under-count
    — for a spend cap, erring high is the safe direction. `tools` schemas add
    prompt tokens too, but the caller can't cheaply pass them here; the 3-char
    ratio's headroom absorbs that."""
    chars = 0
    for m in messages or []:
        c = m.get("content")
        if isinstance(c, str):
            chars += len(c)
        elif c is not None:
            chars += len(str(c))
    chars += len(completion or "")
    return max(1, chars // 3)


class LLMClient:
    def __init__(self, budget: TokenBudget, api_key: str = None, base_url: str = None):
        self.api_key = api_key or config.LLM_API_KEY
        self.base_url = (base_url or config.LLM_API_BASE).rstrip("/")
        self.budget = budget
        self._sem = asyncio.Semaphore(config.LLM_CONCURRENCY)
        self._headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        # Cross-model: some endpoints reject response_format:{json_object} with a
        # 400. We detect that once, drop the field, and remember not to send it
        # again (json_mode still works — parse_json_loose handles the output).
        self._supports_response_format = True

    async def chat(self, messages: list, tools: list = None, temperature: float = 0.2,
                   model: str = None, max_tokens: int = None, json_mode: bool = False) -> dict:
        """Return the assistant `message` dict from a chat completion."""
        self.budget.check()

        requested_model = model or config.LLM_MODEL
        url = f"{self.base_url}/chat/completions"
        payload = {
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = tools
        if max_tokens:
            payload["max_tokens"] = max_tokens
        elif json_mode:
            # Reasoning models spend output tokens on a <think> stream before
            # emitting the JSON; too small a cap truncates mid-think and yields
            # unparseable content. Give structured calls generous headroom.
            payload["max_tokens"] = config.JSON_MODE_MAX_TOKENS
        if json_mode and self._supports_response_format:
            payload["response_format"] = {"type": "json_object"}

        last_err = None
        for attempt in range(config.LLM_MAX_ATTEMPTS):
            # Fall back to a different model after the primary fails twice,
            # but only if it actually is a different model.
            if attempt >= 2 and config.LLM_FALLBACK_MODEL != requested_model:
                payload["model"] = config.LLM_FALLBACK_MODEL
            else:
                payload["model"] = requested_model
            try:
                async with self._sem:
                    resp = await asyncio.to_thread(
                        get_session().post, url,
                        headers=self._headers, json=payload, timeout=config.LLM_TIMEOUT,
                    )
                if resp.status_code == 200:
                    data = resp.json()
                    message = data["choices"][0]["message"]
                    # Strip any inline chain-of-thought so it pollutes neither
                    # JSON parsing nor the Director's main-line context. (Tool
                    # calls are unaffected — reasoning lives in `content`.)
                    if isinstance(message.get("content"), str):
                        message["content"] = strip_reasoning(message["content"])
                    # Budget accounting: trust the provider's usage when present,
                    # else ESTIMATE so the spend guardrails never silently stall
                    # (works across providers that omit a usage block).
                    usage = data.get("usage") or {}
                    total = usage.get("total_tokens")
                    if not total:
                        total = estimate_tokens(messages, message.get("content") or "")
                    self.budget.add(total)
                    return message
                # A 400 that names response_format → this endpoint rejects it.
                # Drop it and retry immediately (don't consume the attempt).
                if (resp.status_code == 400 and "response_format" in payload
                        and "response_format" in resp.text.lower()):
                    self._supports_response_format = False
                    payload.pop("response_format", None)
                    continue
                last_err = f"HTTP {resp.status_code}: {resp.text[:300]}"
            except Exception as e:  # network / JSON / schema errors
                last_err = f"{type(e).__name__}: {e}"
            await asyncio.sleep(min(2 ** attempt, 20) + random.uniform(0, 1))

        raise RuntimeError(f"LLM API failed after {config.LLM_MAX_ATTEMPTS} attempts: {last_err}")

    async def chat_json(self, messages: list, **kwargs) -> dict:
        """Chat in JSON mode and return the parsed object, GUARANTEED to be a dict.

        Models sometimes emit a top-level JSON array even in json mode. Rather
        than let every call site crash on `.get(...)`, coerce here: a one-object
        array becomes that object; any other list is wrapped under 'items' so
        callers still receive a dict and degrade gracefully."""
        msg = await self.chat(messages, json_mode=True, **kwargs)
        obj = parse_json_loose(msg.get("content") or "")
        if isinstance(obj, dict):
            return obj
        if isinstance(obj, list):
            if len(obj) == 1 and isinstance(obj[0], dict):
                return obj[0]
            return {"items": obj}
        return {"value": obj}
