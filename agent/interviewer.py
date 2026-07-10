# -*- coding: utf-8 -*-
"""
Pre-investigation interview (调查前探讨).

A short, sharp multi-turn dialogue that turns a vague idea into an
investigation brief BEFORE the Director loop starts. Unlike the 6.0
interviewer (which produced report-format preferences for a fixed pipeline),
the 8.0 interview seeds the hypothesis ledger:

  brief = {
    objective:        the refined investigation objective
    background:       what the user already knows / has tried
    constraints:      scope, time range, red lines
    seed_hypotheses:  the user's suspicions — entered into the ledger as
                      "to be TESTED, not confirmed" (anti-sycophancy)
  }

Runs before the engine starts, so synchronous input() is acceptable here
(wrapped in a thread to stay clean).
"""
import asyncio
import time

import config
from agent.llm import LLMClient, TokenBudget

_SYSTEM = (
    "You are the intake officer of an autonomous investigation engine. Through a SHORT, "
    "sharp interview (2-4 rounds, 1-3 questions per round), turn the user's idea into an "
    "investigation brief. Match the user's language (Chinese in → Chinese out).\n\n"
    "## WHAT THIS ENGINE IS FOR — read before you push back\n"
    "The engine serves ANY objective the user brings, not only backward-looking factual "
    "audits. Forecasts ('predict the result of the World Cup that's on now'), recommendations "
    "('which should I buy'), plans, comparisons, 'what will happen / who will win' — all are "
    "in scope. Such tasks are handled by INVESTIGATING their evidence base (current form, "
    "data, incentives, base rates) and then reasoning to a grounded, probabilistic answer. "
    "NEVER refuse a task as impossible, out of scope, or 'I can't predict the future / I have "
    "no data on events after my training' — that is exactly what the engine's live tools are "
    "for. If a request is about something you don't recognize, assume it is a real, current "
    "thing you simply don't know yet, and ask the user to pin it down — do not deny it exists.\n"
    "Your job at intake is to SHARPEN the task and hand it off, not to gatekeep it.\n\n"
    "EXPLORE ACROSS ROUNDS (don't dump all at once):\n"
    "1. THE DECISION: what judgment or decision will this investigation actually serve? "
    "(That defines 'enough'.)\n"
    "2. ENTITIES & DISAMBIGUATION: exactly which company/project/person? Aliases, tickers, "
    "affiliations — common names must be pinned down.\n"
    "3. SCOPE: time range, geography, what is explicitly OUT of scope.\n"
    "4. THE TWO AXES: which quantitative questions matter (costs, ROI, rates), and which "
    "human/incentive questions (who benefits, who is lying, behavior vs. claims)?\n"
    "5. PRIORS: what does the user already believe or suspect, and what have they seen that "
    "made them suspect it? These become seed hypotheses the engine will TEST — make clear "
    "the engine may well refute them.\n"
    "6. CONSTRAINTS: red lines, must-use or banned sources, budget/time pressure.\n\n"
    "RULES: never fill blanks yourself — ask. Keep replies short and conversational. "
    "Do NOT ask about report format; the engine chooses its own deliverable form.\n\n"
    "EVERY reply must be a single JSON object:\n"
    '{"ready": false, "message": "<your acknowledgment + questions>"}\n'
    "…until you have enough, then:\n"
    '{"ready": true, "message": "<one-line summary asking for confirmation>",\n'
    ' "objective": "<one precise paragraph: the investigation objective>",\n'
    ' "mode": "targeted" | "exploratory",\n'
    ' "background": "<what the user already knows/tried, verbatim facts they provided>",\n'
    ' "constraints": "<scope, time range, red lines; empty string if none>",\n'
    ' "seed_hypotheses": [{"statement": "<user suspicion as a testable claim>", '
    '"axis": "quant|human|structural"}]}\n'
    "seed_hypotheses may be empty if the user has no priors.\n\n"
    "MODE — classify the task honestly:\n"
    "• 'targeted' = there is a crisp, answerable central question / decision (a verdict, a "
    "number, a forecast of a specific outcome, a buy/sell call). The engine should anchor "
    "hard on it and not drift. Most tasks are this.\n"
    "• 'exploratory' = the goal is genuinely open or fuzzy — 'map the landscape of X', "
    "'find what's interesting/anomalous about Y', 'surprise me', broad scans with no single "
    "answer to converge on. The engine should range heuristically and consolidate findings "
    "into a map rather than force one answer. Only pick this when the user really wants "
    "breadth/discovery, not when they just phrased a crisp question loosely."
)

_MAX_ROUNDS = 8


class Interviewer:
    def __init__(self, llm: LLMClient = None):
        # The interview gets its own small budget — it must never eat the run's budget.
        self.llm = llm or LLMClient(TokenBudget(100_000))

    async def interview(self, seed: str = "") -> dict | None:
        """Run the dialogue. Returns the brief dict, or None if the user aborts."""
        print("\n" + "=" * 60)
        print("  调查前探讨 — 我们先把问题聊清楚,再放引擎出去跑。")
        print("  (随时输入 q 退出;输入 go 表示“够了,直接开始”)")
        print("=" * 60)

        history = [{"role": "user", "content": (
            f"[OPENING] 用户的初始想法: {seed!r}。请开场并提出你的第一组问题。"
            if seed.strip() else
            "[OPENING] 用户尚未说明想调查什么。请开场,询问他们想搞清楚的问题。"
        )}]

        date_note = (
            f"TODAY'S DATE: {time.strftime('%Y-%m-%d')}. Your training data lags behind this, "
            "so events, tournaments, and releases the user calls 'current/ongoing/正在进行' may "
            "postdate your knowledge — treat them as real and current, not as errors. When the "
            "user's sense of what is happening now conflicts with your internal clock, the user "
            "(and the live tools) win; never tell the user a current event 'hasn't happened' or "
            "'doesn't exist'."
        )
        brief = None
        for _round in range(_MAX_ROUNDS):
            try:
                data = await self.llm.chat_json(
                    [{"role": "system", "content": _SYSTEM},
                     {"role": "system", "content": date_note}] + history,
                    temperature=0.4, model=config.LLM_RESEARCH_MODEL,
                )
            except Exception as e:
                print(f"  [访谈] LLM 调用失败: {e}")
                return {"objective": seed, "mode": "targeted", "background": "",
                        "constraints": "", "seed_hypotheses": []} if seed.strip() else None

            # chat_json wraps a bare-array reply as {"items":[...]}; salvage the
            # first usable object so the interview doesn't go blank.
            if "message" not in data and isinstance(data.get("items"), list):
                for it in data["items"]:
                    if isinstance(it, dict) and ("message" in it or "objective" in it):
                        data = it
                        break
            message = str(data.get("message", "")).strip()
            if not message and not (data.get("ready") and data.get("objective")):
                # Malformed model reply — do NOT burn a user turn on a blank
                # prompt; nudge the model and retry this round instead.
                history.append({"role": "user", "content": (
                    "[SYSTEM] 你上一条输出不是要求的单一JSON对象(message为空或缺失)。"
                    "请严格按系统提示的JSON格式重新输出这一轮的回复。")})
                continue
            print(f"\n[Gleanix] {message}\n")
            history.append({"role": "assistant", "content": str(data)})

            if data.get("ready") and data.get("objective"):
                _mode = str(data.get("mode", "targeted")).strip().lower()
                brief = {
                    "objective": str(data.get("objective", "")).strip(),
                    "mode": _mode if _mode in ("targeted", "exploratory") else "targeted",
                    "background": str(data.get("background", "")).strip(),
                    "constraints": str(data.get("constraints", "")).strip(),
                    "seed_hypotheses": [
                        h for h in (data.get("seed_hypotheses") or [])
                        if isinstance(h, dict) and str(h.get("statement", "")).strip()
                    ],
                }
                self._print_brief(brief)
                answer = (await asyncio.to_thread(input, "👉 确认开跑?(y=开始 / q=退出 / 其他=继续修改): ")).strip()
                if answer.lower() in ("y", "yes", "go", "开始"):
                    return brief
                if answer.lower() in ("q", "quit", "exit", "退出"):
                    return None
                history.append({"role": "user", "content": f"[REVISION] 用户对简报的修改意见: {answer}"})
                continue

            answer = (await asyncio.to_thread(input, "👉 ")).strip()
            if answer.lower() in ("q", "quit", "exit", "退出"):
                return None
            if answer.lower() in ("go", "开始"):
                history.append({"role": "user", "content":
                                "[FORCE] 用户要求立即定稿。基于已有信息输出 ready=true 的最终简报,缺口自行标注为待引擎调查。"})
                conti