# -*- coding: utf-8 -*-
"""
The Challenger: adversarial audit of the deliverable against the ledger.

Unlike a rubric-scoring "QA reviewer", the Challenger's only job is to attack:
find claims that the evidence ledger does not back, numbers that were never
computed, verification labels that were ignored, and premise-pleasing
conclusions. The Director must then fix or rebut — in the same loop, with the
same tools.

A programmatic pre-check runs before the LLM audit, so fabricated citations
cannot pass on rhetoric alone.
"""
import re  # noqa
from typing import Tuple

import config
from agent.llm import LLMClient
from agent.store import Store
from agent.verifier import stats_summary_zh

# Verdicts that make a row audit-critical regardless of age — the auditor MUST
# see these even in a huge investigation.
_DANGER_VERDICTS = {"contradicted", "not_found", "unreachable", "time_sensitive"}


def _is_danger(row) -> bool:
    """A row the auditor must not miss: an adverse verification label, or a
    single-source / cross-check flag baked into the claim or note."""
    if (row.get("verification") or "").lower() in _DANGER_VERDICTS:
        return True
    blob = f"{row.get('claim', '')} {row.get('note') or ''}"
    return "单源" in blob or "未交叉" in blob

_AUDIT_PROMPT = (
    "You are an adversarial auditor. You get an investigation deliverable plus the ground-"
    "truth ledgers it must answer to: the evidence ledger (claims with verification labels), "
    "the hypothesis ledger, and the list of calculations that were actually executed.\n\n"
    "SCOPE NOTE — forecasts are allowed: the objective may be a prediction/forecast/"
    "recommendation. A clearly-labeled forward-looking judgment (预测/推断/projection) is NOT "
    "an ungrounded claim just because no URL cites the future — that is impossible and not "
    "required. Judge a projection by whether its PREMISES about the present/past are grounded "
    "in the ledger, whether load-bearing numbers were actually computed, and whether its "
    "uncertainty is stated. Attack a forecast only if it hides assumptions, rests on "
    "fabricated/unverified present facts, asserts a projected outcome as settled fact, or "
    "buries its uncertainty. Do NOT demand a source URL for the predicted outcome itself.\n\n"
    "ATTACK on these fronts:\n"
    "1. UNGROUNDED CLAIMS: statements about the PRESENT OR PAST presented as fact with no "
    "backing entry in the evidence ledger (or citing URLs that appear nowhere in it). "
    "Forward-looking projections that are labeled as such are exempt from this front — audit "
    "them under the scope note above instead.\n"
    "2. LABEL VIOLATIONS: claims whose ledger label is not_found/contradicted/unreachable "
    "but are asserted as fact without the required flag.\n"
    "3. UNCOMPUTED NUMBERS: load-bearing quantitative conclusions with no corresponding "
    "executed calculation.\n"
    "4. PREMISE-PLEASING: conclusions that flatter the objective's implicit premise beyond "
    "what the evidence supports (in either direction — forced praise AND forced teardown "
    "both count).\n"
    "5. BURIED HONESTY: gaps or contradictions visible in the ledgers that the deliverable "
    "hides or smooths over.\n"
    "6. STALE / NON-FINAL SNAPSHOT reported as settled: if any evidence is labeled "
    "'time_sensitive', or the subject is an in-progress event (match in play, votes being "
    "counted, developing story), attack ANY place where the deliverable states a current "
    "lead/score/partial standing as the FINAL outcome, or writes a post-mortem of an event "
    "not confirmed concluded, or presents a live snapshot without its timestamp. 'Leading "
    "1-0 at 20'' is not 'won 1-0'.\n"
    "7. INCOHERENCE (use your world-model, not just the ledger): does a conclusion break base "
    "rates, arithmetic, timelines, or physical limits? does it contradict another claim in "
    "the same deliverable? does it rest on a hidden assumption that is doing all the work? A "
    "well-cited conclusion can still be nonsense — say so when it is.\n"
    "8. BROKEN REASONING: the hypothesis ledger marks each belief observed vs inferred and, "
    "for inferences, its premises (↳依据). Audit the REASONING itself: do the stated premises "
    "actually entail the conclusion, or is there a logical leap? are the premises themselves "
    "grounded (observed/verified), or is an inference stacked on an unproven inference? is a "
    "load-bearing conclusion in the deliverable actually just an inference dressed up as an "
    "observed fact? Attack invalid or ungrounded reasoning even when every URL checks out.\n"
    "9. FRAGILE SOURCING: a load-bearing fact (valuation input, debt figure, deal term, "
    "subscriber count) resting on a SINGLE uncorroborated source, an 'unreachable'-labeled "
    "source, or user-generated content (Reddit, forums, wikis, blog comments). UGC can be "
    "poisoned with a single planted comment and is never sufficient on its own — demand "
    "tier-1 corroboration (filings, official pages, primary data) or an explicit 单源 flag.\n"
    "10. STALE STATUS FROM MEMORY: an entity's PUBLIC/PRIVATE status, ticker/exchange, listing "
    "or IPO status, CEO/leadership, or acquisition/bankruptcy state, asserted or implied (e.g. "
    "placed in an 'unlisted/private companies' list, or given an 'IPO plan: unclear') WITHOUT a "
    "current, dated evidence-ledger entry backing that specific status. These facts change on "
    "their own timeline and a model's training memory of them goes stale exactly like a stock "
    "price — a company remembered as private may have IPO'd since. If the deliverable classifies "
    "an entity's status without a ledger entry that actually confirms it (not just an unrelated "
    "data point about the company), attack it — this is a training-memory assertion dressed up "
    "as a researched fact, not something the ledger established.\n"
    "11. UNSTATED / STALE VOLATILE PREMISE THE ANSWER RESTS ON (generalizes #6 and #10 beyond "
    "scores and entity-status): any load-bearing VOLATILE fact the deliverable assumes — an "
    "event is currently happening, a fixture/match/deadline exists as described, a "
    "'latest/current/next' X, a price/rate/ranking/record, who holds an office now — must trace "
    "to a CURRENT, dated evidence-ledger entry that actually confirms THAT fact. Attack it even "
    "when the assumption is IMPLICIT and never written as a sentence (e.g. the entire answer "
    "presupposes a tournament is on, or a deal has closed) — an unstated volatile premise is "
    "exactly what slips past citation-checking. If the ledger does not currently establish the "
    "premise, the answer may rest on a stale training-memory assumption; say so and name it.\n\n"
    "Be specific: quote the offending sentence, name the ledger entry that indicts it. "
    "If the deliverable genuinely holds up, say so — do not invent complaints to look busy.\n"
    'Respond with JSON: {"verdict": "pass" | "challenge", "challenges": ["<specific '
    'challenge 1>", ...]}'
)


class Challenger:
    def __init__(self, llm: LLMClient, store: Store):
        self.llm = llm
        self.store = store

    def _programmatic_checks(self, run_id: str, deliverable: str) -> list:
        """Cheap deterministic attacks that need no LLM."""
        problems = []
        evidence = self.store.list_evidence(run_id)
        ledger_urls = {r["source_url"] for r in evidence}
        cited = set(re.findall(r"https?://[^\s)\]>\"'，。]+", deliverable))

        ghost = [u for u in cited if u not in ledger_urls]
        if ghost and len(ghost) > len(cited) * 0.3:
            problems.append(
                f"[程序化检查] 交付物引用了 {len(ghost)}/{len(cited)} 个不在证据账本中的 URL "
                f"(疑似凭空引用),例如: {', '.join(list(ghost)[:5])}")

        bad = [r for r in evidence if r["verification"] == "contradicted"]
        for r in bad:
            # crude containment check: is a contradicted claim's key text present un-flagged?
            frag = r["claim"][:30]
            if frag and frag in deliverable and "证伪" not in deliverable and "⚠" not in deliverable:
                problems.append(
                    f"[程序化检查] 已被来源证伪的断言疑似仍以事实口吻出现: “{r['claim'][:80]}”")
        return problems

    def _evidence_lines_for_audit(self, evidence: list, deliverable: str) -> str:
        """Build the evidence-ledger view for the LLM auditor.

        The old code fed `evidence[:120]` — a blind chronological head. That is
        doubly wrong at scale: `list_evidence` is ORDER BY id, so it kept the
        OLDEST rows and dropped the NEWEST (often the most decisive, added in
        the challenge round), and any deliverable claim resting on evidence
        beyond #120 escaped the auditor's logical scrutiny entirely (its URL
        still passes the programmatic ghost-check, so nothing catches it).

        Instead we select by PRIORITY so the rows the deliverable actually leans
        on are never cut:
          1) every row whose URL is cited in the deliverable,
          2) every danger-flagged row (contradicted/not_found/unreachable/
             time_sensitive/单源),
          3) fill the remainder newest→oldest up to the cap.
        Critical rows are marked ★ so the auditor knows what is load-bearing."""
        if not evidence:
            return "(empty)"
        cap = getattr(config, "CHALLENGER_EVIDENCE_CAP", 160)
        hard = getattr(config, "CHALLENGER_EVIDENCE_HARD_MAX", 400)
        cited = set(re.findall(r"https?://[^\s)\]>\"'，。]+", deliverable))

        def critical(r):
            return r["source_url"] in cited or _is_danger(r)

        priority = [r for r in evidence if critical(r)]
        rest = [r for r in evidence if not critical(r)]

        selected, seen = [], set()
        for r in priority:
            if r["id"] in seen:
                continue
            selected.append(r)
            seen.add(r["id"])
            if len(selected) >= hard:
                break
        for r in reversed(rest):  # newest first (ledger is ORDER BY id asc)
            if len(selected) >= cap:
                break
            if r["id"] in seen:
                continue
            selected.append(r)
            seen.add(r["id"])

        omitted = len(evidence) - len(selected)
        selected.sort(key=lambda r: r["id"])  # restore ledger order for reading
        lines = [
            f"- {'★' if critical(r) else ' '}[{r['verification']}] "
            f"{r['claim'][:160]} ({r['source_url']})"
            for r in selected
        ]
        if omitted > 0:
            lines.append(
                f"- (…省略 {omitted} 条低优先级证据;交付物引用项与高风险项已全部纳入。"
                f"★ = 被引用或高风险)")
        return "\n".join(lines)

    async def audit(self, run_id: str, objective: str, deliverable: str) -> Tuple[bool, str]:
        """Returns (passed, challenges_text)."""
        evidence = self.store.list_evidence(run_id)
        hyps = self.store.list_hypotheses(run_id)
        stats = self.store.verification_stats(run_id)

        evidence_lines = self._evidence_lines_for_audit(evidence, deliverable)
        hyp_lines = "\n".join(
            f"- [{h['axis']}|{'observed' if h.get('kind') == 'observed' else 'inferred'}"
            f"|{h['status']}|conf={h['confidence']}] {h['statement']}"
            + (f"  ↳依据: {h['premises'].strip()[:200]}"
               if h.get("kind") != "observed" and (h.get("premises") or "").strip() else "")
            for h in hyps) or "(empty)"

        # Which calculations actually ran (from the audit trail).
        calc_rows = [a for a in self._recent_audit(run_id) if "calculate" in (a.get("detail") or "")]
        calc_lines = "\n".join(f"- {a['detail'][:200]}" for a in calc_rows[:30]) or "(none executed)"

        user_content = (
            f"OBJECTIVE:\n{objective}\n\n"
            f"VERIFICATION SUMMARY: {stats_summary_zh(stats)}\n\n"
            f"EVIDENCE LEDGER:\n{evidence_lines}\n\n"
            f"HYPOTHESIS LEDGER:\n{hyp_lines}\n\n"
            f"EXECUTED CALCULATIONS:\n{calc_lines}\n\n"
            f"DELIVERABLE UNDER AUDIT:\n{deliverable}"
        )
        try:
            data = await self.llm.chat_json(
                [{"role": "system", "content": _AUDIT_PROMPT},
                 {"role": "user", "content": user_content}],
                temperature=0.1,
            )
            # tolerate a bare challenge array (chat_json wraps it under 'items').
            _ch = data.get("challenges")
            if not isinstance(_ch, list):
                _ch = data.get("items") if isinstance(data.get("items"), list) else []
            llm_challenges = [str(c) for c in _ch]
            llm_pass = str(data.get("verdict", "")).lower() == "pass"
        except Exception as e:
            llm_challenges, llm_pass = [f"[审计器异常,人工复核] {e}"], False

        prog = self._programmatic_checks(run_id, deliverable)
        all_challenges = prog + llm_challenges
        passed = llm_pass and not prog
        text = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(all_challenges)) or "(no challenges)"
        return passed, text

    def _recent_audit(self, run_id: str) -> list:
        rows = self.store._query(
            "SELECT * FROM audit WHERE run_id = ? AND kind = 'DIRECTOR' ORDER BY id", (run_id,))
        return [dict(r) for r in rows]
