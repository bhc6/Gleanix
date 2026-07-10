# -*- coding: utf-8 -*-
"""
QA Reflector.

Changes vs the old version:
  - The citation dimension is COMPUTED from real verification results
    (Verifier actually fetched the cited pages), not from counting URL-shaped
    strings — which rewarded fabricated citations.
  - Returns full scores; the orchestrator re-checks after revision and keeps
    the better-scoring version (the old flow shipped revisions unreviewed).
"""
import re
from typing import Tuple

import config
from agent.llm import LLMClient

_SYSTEM_PROMPT = (
    "You are a strict QA reviewer for research reports. Score these 4 dimensions (0-20 each):\n"
    "1. honesty: Does the report clearly mark unverified claims (⚠ 未经核实), refuted claims, "
    "and gaps ([DATA UNAVAILABLE])? Papering over missing data or asserting unverified claims "
    "as fact = low score.\n"
    "2. data_density: Specific numbers, dates, amounts, named sources. 15+ concrete data "
    "points for full marks.\n"
    "3. analytical_depth: Cross-comparisons, tables, timelines, and reasoning beyond "
    "restating findings.\n"
    "4. structure: Clear organization; tables for quantitative comparisons; a bibliography "
    "and a verification-status section at the end.\n\n"
    'Respond with JSON: {"scores": {"honesty": N, "data_density": N, "analytical_depth": N, '
    '"structure": N}, "feedback": "specific, actionable items to fix"}'
)


def _citation_score(report: str, stats: dict) -> int:
    """0-20, computed programmatically from verification results.

    Coverage: unique URLs actually cited in the report (up to 8 for full marks).
    Integrity: fraction of checked evidence that was supported.
    """
    unique_urls = len(set(re.findall(r"https?://[^\s)\]>\"']+", report)))
    coverage = min(1.0, unique_urls / 8.0)

    checked = (stats.get("supported", 0) + stats.get("not_found", 0)
               + stats.get("contradicted", 0))
    if checked > 0:
        integrity = stats.get("supported", 0) / checked
    else:
        integrity = 0.5  # nothing was checkable — neither reward nor destroy
    return round(20 * coverage * (0.4 + 0.6 * integrity))


class Reflector:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    async def reflect(self, objective: str, report: str, stats: dict) -> Tuple[bool, str, dict]:
        """Returns (passed, feedback, scores). Total is out of 100 across 5 dims."""
        data = await self.llm.chat_json(
            [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": f"Objective: {objective}\n\nReport:\n{report}"},
            ],
            temperature=0.1,
        )
        raw = data.get("scores", {}) if isinstance(data, dict) else {}
        scores = {
            k: max(0, min(20, int(raw.get(k, 0) or 0)))
            for k in ("honesty", "data_density", "analytical_depth", "structure")
        }
        scores["citation_integrity"] = _citation_score(report, stats)

        total = sum(scores.values())
        passed = (total >= config.QA_PASS_TOTAL
                  and all(v >= config.QA_PASS_MIN_DIMENSION for v in scores.values()))

        feedback = str(data.get("feedback", "")) if isinstance(data, dict) else ""
        if scores["citation_integrity"] < config.QA_PASS_MIN_DIMENSION:
            feedback += (
                "\n[Programmatic check] Citation integrity is weak: too few unique cited URLs "
                "or too many claims failed source verification. Remove or clearly flag "
                "unsupported claims."
            )
        return passed, feedback.strip(), {**scores, "total": total}
