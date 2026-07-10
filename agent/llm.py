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
import json
import random
import threading

import config
from agent.exceptions import BudgetExceededError
from agent.http_client import get_session


class TokenBudget:
    """Thread-safe token accounting with a phase ceiling.

    `limit` is the hard cap for the run. `ceiling` can be set lower during
    the research phase so that verification/synthesis/QA always have
    headroom left to finish.
    """

    def __init__(self, limit: int):
        self.limit = int(limit)
        self.ceiling = int(limit)
        self.used = 0
        self._lock = threading.Lock()

    def set_ceiling(self, ceiling: int):
        with self._lock:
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
        return max(0, self.limit - self.used)


def parse_json_loose(text: str):
    """Parse JSON that may be wrapped in markdown fences or prose.

    May return a dict OR a list (a model can emit a top-level array). Callers
    that require a dict should use LLMClient.chat_json, which coerces."""
    if not text:
        raise ValueError("Empty LLM response, cannot parse JSON.")
    stripped = text.strip()
    # Strip ```json ... ``` fences
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[-1]
        if stripped.rstrip().endswith("```"):
            stripped = stripped.rstrip()[:-3]
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass
    # Scan for the first decodable JSON object/array
    decoder = json.JSONDecoder()
    for i, ch in enumerate(stripped):
        if ch in "{[":
            try:
                obj, _ = decoder.raw_decode(stripped[i:])
                return obj
            except json.JSONDecodeError:
                continue
    raise ValueError(f"Could not extract JSON from LLM response: {text[:200]}")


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
        if json_mode:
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
                    usage = data.get("usage") or {}
                    self.budget.add(usage.get("total_tokens", 0))
                    return data["choices"][0]["message"]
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
