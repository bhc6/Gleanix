# -*- coding: utf-8 -*-
"""
Synthesizer: merge verified findings into a cited report.

Persona change vs the old system: NEUTRAL analyst instead of "cynical
short-seller". A permanently adversarial persona is just inverted
sycophancy — it forces "lethal contradictions" onto subjects that don't
have any. Critical findings should come from the evidence, not the prompt.
"""
import config
from agent.llm import LLMClient
from agent.store import Store
from agent.verifier import stats_summary_zh

_SYSTEM_PROMPT = (
    "You are a senior research analyst writing an evidence-based report in Chinese "
    "(key technical terms may keep English in parentheses).\n\n"
    "STRICT REQUIREMENTS:\n"
    "1. EVIDENCE ONLY: every factual claim must carry an inline source URL taken from the "
    "provided findings/evidence. Never invent facts, numbers, or URLs.\n"
    "2. HONOR VERIFICATION LABELS: claims marked supported can be stated plainly; claims "
    "marked not_found/unverified must be flagged as '⚠ 未经核实'; claims marked "
    "contradicted must be excluded or explicitly reported as refuted; unreachable sources "
    "must be flagged as '来源不可达'.\n"
    "3. ADMIT GAPS: where data is missing, write '[DATA UNAVAILABLE]' and leave the gap "
    "visible instead of papering over it.\n"
    "4. NEUTRALITY: follow the evidence. If it supports the objective's premise, say so; if "
    "it undermines the premise, say that. Do not manufacture drama in either direction.\n"
    "5. STRUCTURE: use Markdown. Put quantitative comparisons in tables; use a Mermaid "
    "diagram (timeline/flowchart) only when it genuinely clarifies relationships.\n"
    "6. DENSITY: no filler. Lead with the key findings and their confidence levels.\n"
    "7. SERENDIPITY: include a '意外发现' section highlighting verified findings that were "
    "unexpected relative to the objective — anomalies, contradictions, surprising "
    "connections (findings from questions marked [主动探索] often belong here). If nothing "
    "was surprising, say so in one line instead of forcing it.\n"
    "8. END with: (a) a '证据核验情况' section reproducing the verification summary, and "
    "(b) a '参考来源' bibliography listing every cited URL."
)


def _evidence_table(evidence: list) -> str:
    if not evidence:
        return "(no structured evidence collected)"
    lines = []
    for r in evidence:
        note = f" | note: {r['note']}" if r.get("note") else ""
        lines.append(f"- [{r['verification']}] {r['claim']} (source: {r['source_url']}){note}")
    return "\n".join(lines)


class Synthesizer:
    def __init__(self, llm: LLMClient, store: Store):
        self.llm = llm
        self.store = store

    async def synthesize(self, run_id: str, objective: str, task_findings: list, stats: dict) -> str:
        """task_findings: list of (question, findings_markdown_or_failure_note)."""
        findings_block = "\n\n".join(
            f"### 研究问题: {q}\n{f}" for q, f in task_findings
        )
        evidence_block = _evidence_table(self.store.list_evidence(run_id))
        user_content = (
            f"Research objective:\n{objective}\n\n"
            f"=== FINDINGS PER QUESTION ===\n{findings_block}\n\n"
            f"=== VERIFIED EVIDENCE LEDGER (with verification labels) ===\n{evidence_block}\n\n"
            f"=== VERIFICATION SUMMARY ===\n{stats_summary_zh(stats)}\n\n"
            "Write the final report now."
        )
        msg = await self.llm.chat(
            [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            temperature=0.3,
            max_tokens=8000,
        )
        return msg.get("content") or ""

    async def revise(self, report: str, feedback: str) -> str:
        """One bounded revision pass driven by QA feedback. No new research —
        the reviser may only restructure, re-label, or delete unsupported content."""
        msg = await self.llm.chat(
            [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": (
                    "Below is your previous report and QA feedback. Produce an improved "
                    "version. You may NOT add new facts or new URLs — only restructure, "
                    "clarify, fix labeling, or remove unsupported claims.\n\n"
                    f"=== QA FEEDBACK ===\n{feedback}\n\n=== PREVIOUS REPORT ===\n{report}"
                )},
            ],
            temperature=0.2,
            max_tokens=8000,
        )
        return msg.get("content") or report
