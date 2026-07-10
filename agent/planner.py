# -*- coding: utf-8 -*-
"""
Planner: decompose an objective into INDEPENDENT, PARALLEL research questions.

Changes vs the old planner:
  - No fake trailing "synthesize everything" task (synthesis is a dedicated
    pipeline phase that runs AFTER all research completes — the old design
    ran it concurrently with zero findings available).
  - Questions must be independently answerable, because they really do run
    in parallel with no shared context.
  - Output clamped to config.MAX_RESEARCH_TASKS.
"""
from typing import List

import config
from agent.llm import LLMClient

_SYSTEM_PROMPT = (
    "You are a research planner. Decompose the user's objective into 3-{max_tasks} specific "
    "research questions.\n\n"
    "METHODOLOGY:\n"
    "1. MECE: questions must be mutually exclusive and collectively cover the objective.\n"
    "2. INDEPENDENT: each question will be answered by a separate analyst IN PARALLEL with "
    "no shared context — never write a question that depends on another question's answer, "
    "and never include a 'summarize/synthesize previous findings' task.\n"
    "3. QUANTITATIVE vs QUALITATIVE: separate hard-data questions (numbers, dates, specs, "
    "funding) from narrative/context questions.\n"
    "4. CONTRARIAN CHECK: include one question that actively looks for evidence AGAINST the "
    "objective's implicit premise, phrased neutrally (e.g. 'What credible criticisms or "
    "counter-evidence exist regarding X?').\n"
    "5. DISAMBIGUATION: for people/entities with common names, embed distinguishing metadata "
    "in the question itself (affiliation, project, domain) so analysts cannot drift to a "
    "homonym.\n\n"
    'Respond with JSON only: {{"tasks": ["question 1", "question 2", ...]}}'
)


class Planner:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    async def plan(self, objective: str) -> List[str]:
        data = await self.llm.chat_json(
            [
                {"role": "system", "content": _SYSTEM_PROMPT.format(max_tasks=config.MAX_RESEARCH_TASKS)},
                {"role": "user", "content": f"Objective: {objective}"},
            ],
            temperature=0.1,
        )
        tasks = data.get("tasks") if isinstance(data, dict) else data
        if not isinstance(tasks, list) or not tasks:
            raise ValueError(f"Planner returned no usable tasks: {data}")
        tasks = [str(t).strip() for t in tasks if str(t).strip()]
        return tasks[: config.MAX_RESEARCH_TASKS]
