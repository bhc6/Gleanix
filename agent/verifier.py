# -*- coding: utf-8 -*-
"""
Adversarial citation verifier.

The old Reflector rewarded "10+ URLs" without ever opening one — an incentive
to fabricate plausible citations. This module actually re-fetches cited pages
and checks whether they support the claims that cite them.

Verdicts per evidence row:
  supported     - page text supports the claim
  not_found     - page loaded but does not contain support for the claim
  contradicted  - page text contradicts the claim
  unreachable   - page could not be fetched (dead link, JS-only, blocked)
  unverified    - not sampled (budget) — reported honestly as unchecked
"""
import asyncio
from collections import defaultdict

import config
from agent import tools
from agent.llm import LLMClient
from agent.store import Store

_VERIFY_PROMPT = (
    "You are a fact-check assistant. You get the text of a web page and a list of claims "
    "that cite this page as their source. For EACH claim, decide:\n"
    "- 'supported': the page text supports the claim (paraphrase is fine)\n"
    "- 'not_found': the page text neither supports nor contradicts the claim\n"
    "- 'contradicted': the page text contradicts the claim\n"
    "- 'time_sensitive': the page DOES support the claim, but the page is covering an "
    "IN-PROGRESS / developing event (live blog, 'LIVE', running minute markers, 'updating', "
    "provisional/partial results) so the claim reflects a SNAPSHOT that may already be stale "
    "or non-final. Use this whenever a claim states a current standing/score/lead/partial "
    "count of something that had not clearly CONCLUDED on the page (no FT/final/结束 marker).\n"
    "Judge ONLY from the given page text. Do not use outside knowledge.\n"
    'Respond with JSON: {"verdicts": [{"id": <claim id>, "verdict": '
    '"supported|not_found|contradicted|time_sensitive", "note": "<short reason; for '
    'time_sensitive, name the snapshot moment, e.g. \'live, 20th minute\'>"}]}'
)


class Verifier:
    def __init__(self, llm: LLMClient, store: Store):
        self.llm = llm
        self.store = store

    async def verify_run(self, run_id: str, progress=print, priority_urls: set = None) -> dict:
        """Verify a sample of cited URLs; returns verification stats.

        priority_urls (optional): URLs to check FIRST — pass the URLs actually
        cited by the deliverable for claim-level auditability (audit what was
        shipped, not merely what was collected). Already-verified rows are
        skipped, so repeated passes extend coverage instead of re-fetching."""
        evidence = self.store.list_evidence(run_id)
        if not evidence:
            progress("  [Verifier] No structured evidence to verify.")
            return self.store.verification_stats(run_id)

        by_url = defaultdict(list)
        for row in evidence:
            by_url[row["source_url"]].append(row)

        # Only rows still 'unverified' need work; re-fetching settled URLs wastes budget.
        pending = []
        for url, rows in by_url.items():
            todo = [r for r in rows if r["verification"] == "unverified"]
            if todo:
                pending.append((url, todo))
        if not pending:
            progress("  [Verifier] Nothing left unverified.")
            return self.store.verification_stats(run_id)
        # Deliverable-cited sources first, then most-cited.
        pending.sort(key=lambda kv: (0 if (priority_urls and kv[0] in priority_urls) else 1,
                                     -len(kv[1])))
        sampled = pending[: config.VERIFY_SAMPLE_SIZE]
        n_pri = sum(1 for u, _ in sampled if priority_urls and u in priority_urls)
        progress(f"  [Verifier] Checking {len(sampled)} of {len(pending)} pending sources "
                 f"({n_pri} deliverable-cited prioritized; {config.VERIFY_CONCURRENCY} in parallel)...")

        sem = asyncio.Semaphore(config.VERIFY_CONCURRENCY)

        import re as _re
        _tweet_pat = _re.compile(r"https?://(x|twitter)\.com/[^/]+/status/\d+")

        async def verify_url(url: str, rows: list):
            async with sem:
                if _tweet_pat.match(url):
                    # Tweets sit behind a JS/login wall; oEmbed is the honest route.
                    page = await tools.fetch_tweet(url)
                else:
                    page = await tools.fetch_page(url, max_chars=config.VERIFY_PAGE_CHARS)
                if page.startswith("[ERROR]") or page.startswith("[EMPTY PAGE]"):
                    for r in rows:
                        self.store.set_evidence_verification(r["id"], "unreachable", page[:300])
                    self.store.audit(run_id, "VERIFY", f"unreachable: {url}")
                    return

                claims_text = "\n".join(f'- id {r["id"]}: {r["claim"]}' for r in rows)
                try:
                    data = await self.llm.chat_json(
                        [
                            {"role": "system", "content": _VERIFY_PROMPT},
                            {"role": "user", "content": f"PAGE URL: {url}\n\nPAGE TEXT:\n{page}\n\nCLAIMS:\n{claims_text}"},
                        ],
                        temperature=0.0,
                    )
                    # tolerate a model that returns the verdict array bare (chat_json
                    # then wraps it under 'items') instead of {"verdicts": [...]}.
                    vlist = data.get("verdicts")
                    if not isinstance(vlist, list):
                        vlist = data.get("items") if isinstance(data.get("items"), list) else []
                    verdicts = {int(v["id"]): v for v in vlist if isinstance(v, dict) and "id" in v}
                except Exception as e:
                    self.store.audit(run_id, "VERIFY_ERROR", f"{url}: {e}")
                    return

                for r in rows:
                    v = verdicts.get(r["id"])
                    if v and v.get("verdict") in ("supported", "not_found", "contradicted", "time_sensitive"):
                        self.store.set_evidence_verification(r["id"], v["verdict"], (v.get("note") or "")[:300])

        await asyncio.gather(*(verify_url(url, rows) for url, rows in sampled))

        stats = self.store.verification_stats(run_id)
        progress(f"  [Verifier] Result: {stats}")
        return stats


def stats_summary_zh(stats: dict) -> str:
    """Human-readable Chinese one-liner for reports/logs."""
    total = stats.get("total", 0)
    if not total:
        return "无结构化证据可核验。"
    ts = stats.get("time_sensitive", 0)
    return (
        f"共 {total} 条证据:核实支持 {stats.get('supported', 0)} 条,"
        f"来源页未找到依据 {stats.get('not_found', 0)} 条,"
        f"与来源矛盾 {stats.get('contradicted', 0)} 条,"
        + (f"时效性/进行中快照(可能已非最终) {ts} 条," if ts else "")
        + f"来源不可达 {stats.get('unreachable', 0)} 条,"
        f"未抽检 {stats.get('unverified', 0)} 条。"
    )
