# -*- coding: utf-8 -*-
"""
Thin bootstrap around the Director loop (Investigation Loop Engine).

The orchestrator no longer owns research logic — there are no fixed phases.
It only provides what a free-running agent loop must not be trusted to
provide for itself:

  - lifecycle: SQLite store, tool registry (built-ins + MCP), Chromium teardown
  - the token budget and its loop ceiling
  - persistence guarantees: the deliverable is ALWAYS saved to disk,
    including emergency deliverables assembled from the ledger
  - resume: the director conversation is checkpointed per turn
"""
import asyncio
import sys
import time
from contextlib import AsyncExitStack

import config
from agent.director import Director
from agent.exceptions import BudgetExceededError
from agent.llm import LLMClient, TokenBudget
from agent.mcp_tools import load_mcp_servers
from agent.store import Store
from agent.tools import build_default_registry


def _banner(text: str, tag: str = ""):
    line = "=" * 60
    print(f"\n{line}\n{tag}  {text}\n{line}")
    sys.stdout.flush()


def _progress(text: str, emoji: str = ">>>"):
    print(f"  [{time.strftime('%H:%M:%S')}] {emoji} {text}")
    sys.stdout.flush()


async def run_deep_search(objective: str = "", resume_run_id: str = None,
                          token_budget: int = None, brief: dict = None,
                          mode: str = None) -> str:
    """Run (or resume) an investigation. Returns the deliverable markdown.

    `brief` (optional) comes from the pre-investigation interview:
    {objective, background, constraints, seed_hypotheses:[{statement, axis}]}.
    Background/constraints are woven into the objective; seed hypotheses are
    entered into the ledger as user priors TO BE TESTED, not confirmed.

    `mode` (optional) forces the investigation mode ('targeted'|'exploratory').
    Precedence for a new run: explicit `mode` arg > brief's classification >
    'targeted'. Ignored on resume (the stored mode stands).
    """
    if brief and not resume_run_id:
        objective = brief.get("objective") or objective
        extras = []
        if brief.get("background"):
            extras.append(f"[用户已知背景]\n{brief['background']}")
        if brief.get("constraints"):
            extras.append(f"[范围与约束]\n{brief['constraints']}")
        if extras:
            objective = objective + "\n\n" + "\n\n".join(extras)
    store = Store(config.DB_PATH)
    budget = TokenBudget(token_budget or config.TOKEN_BUDGET)
    llm = LLMClient(budget)

    total_start = time.time()

    # ---------- bootstrap / resume ----------
    if resume_run_id:
        run = store.get_run(resume_run_id)
        if not run:
            raise ValueError(f"No run found with id '{resume_run_id}'.")
        run_id, objective = run["id"], run["objective"]
        _banner(f"RESUMING INVESTIGATION {run_id}", "[Resume]")
        budget.add(run.get("tokens_used") or 0)
        # Zombie tasks stuck in 'running' when the process died: mark honestly.
        for t in store.list_tasks(run_id, statuses=["running"]):
            store.set_task(t["id"], "failed", "[INTERRUPTED] Engine died while this task was running.")
            _progress(f"Marked interrupted task #{t['id']} as failed.", "[!]")
        if budget.remaining <= 0:
            _progress(f"Previous session already spent {budget.used:,} tokens — "
                      f"raise the budget: python main.py --resume {run_id} --budget <bigger>", "[!]")
    else:
        if not objective.strip():
            raise ValueError("Objective must not be empty.")
        # Mode precedence: explicit arg (--mode) > interview brief's classification
        # > default targeted. store.create_run validates the enum (bad value → targeted).
        resolved_mode = mode or (brief or {}).get("mode", "targeted")
        run_id = store.create_run(objective, mode=resolved_mode)
        _banner(f"NEW INVESTIGATION {run_id}", "[Start]")
        _progress(f"Investigation mode: {resolved_mode}", "[OK]")
        # Seed the hypothesis ledger with the user's priors (from the interview).
        for h in (brief or {}).get("seed_hypotheses") or []:
            hid = store.upsert_hypothesis(
                run_id, h["statement"], h.get("axis", "structural"),
                confidence=0.5,
                rationale="用户访谈中的先验判断 —— 待检验,而非待证实。引擎证伪它与证实它同等有价值。",
                status="open")
            _progress(f"Seed hypothesis #{hid}: {h['statement'][:80]}", "[+]")

    workspace = config.WORKSPACES_DIR / run_id
    workspace.mkdir(parents=True, exist_ok=True)

    # Live investigation board (local, read-only; never blocks the run).
    if config.BOARD_ENABLED:
        try:
            from agent.board import start_board
            board_url = start_board(config.DB_PATH)
            _banner(f"LIVE BOARD: {board_url}/?run={run_id}", "[Board]")
        except Exception as e:
            _progress(f"Board failed to start (run continues): {e}", "[!]")

    deliverable = ""
    try:
        async with AsyncExitStack() as stack:
            registry = build_default_registry()
            from agent.vision import register_vision_tool
            register_vision_tool(registry, llm)
            mcp_count = await load_mcp_servers(registry, stack, progress=_progress)
            _progress(f"Tool registry ready: {len(registry)} tools "
                      f"({mcp_count} from MCP servers).", "[OK]")

            # The loop may spend up to LOOP_BUDGET_FRACTION; the reserve pays
            # for the challenge round and final delivery.
            budget.set_ceiling(int(budget.limit * config.LOOP_BUDGET_FRACTION))
            store.set_run_status(run_id, "directing")

            _banner("DIRECTOR LOOP - the model decides every move from here", "[Loop]")
            director = Director(llm, store, registry, workspace)
            deliverable = await director.run(run_id, objective, progress=_progress)
            store.set_run_status(run_id, "done", tokens_used=budget.used)

    except (KeyboardInterrupt, asyncio.CancelledError):
        store.set_run_status(run_id, "interrupted", tokens_used=budget.used)
        _progress(f"Interrupted. Everything is checkpointed — resume with:", "[!]")
        _progress(f"    python main.py --resume {run_id}", "[!]")
        raise
    except BudgetExceededError:
        _progress("Hard token budget exhausted.", "[!]")
        deliverable = deliverable or "[RUN ABORTED] Token budget exhausted before delivery."
        store.set_run_status(run_id, "failed", tokens_used=budget.used)
    except Exception:
        store.set_run_status(run_id, "failed", tokens_used=budget.used)
        raise
    finally:
        # Shut down the shared Chromium instance, if it was started.
        try:
            from agent.browser import shutdown_browser
            await shutdown_browser()
        except Exception:
            pass
        # The deliverable on disk must always reflect the best we have.
        if deliverable:
            report_path = workspace / "deliverable.md"
            report_path.write_text(deliverable, encoding="utf-8")
            store.set_run_status(run_id, store.get_run(run_id)["status"],
                                 report_path=str(report_path), tokens_used=budget.used)
            _progress(f"Deliverable saved to {report_path} ({len(deliverable)} chars)", "[OK]")
            # Audit dossier: single offline HTML — "不要信我们,来查账".
            try:
                from agent.dossier import generate_dossier
                dossier_path = generate_dossier(store, run_id, deliverable, workspace)
                _progress(f"Audit dossier: {dossier_path}", "[OK]")
            except Exception as e:
                _progress(f"Dossier generation failed (deliverable unaffected): {e}", "[!]")
        elapsed = time.time() - total_start
        _banner(f"INVESTIGATION {run_id} FINISHED - {elapsed:.0f}s ({elapsed / 60:.1f} min), "
                f"tokens used: {budget.used:,}", "[Done]")
        store.close()

    return deliverable
