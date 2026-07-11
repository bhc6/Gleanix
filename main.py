# -*- coding: utf-8 -*-
"""
Gleanix - Investigation Loop Engine
Main entry point.
"""
import asyncio
import sys

import click
from rich.console import Console

from agent.orchestrator import run_deep_search

console = Console()


@click.command()
@click.option("--objective", type=str, required=False,
              help="The investigation objective. Omit it to enter the pre-investigation interview.")
@click.option("--resume", type=str, required=False,
              help="Resume a run by its run id (e.g. run_1783416052_a1b2c3).")
@click.option("--budget", type=int, required=False,
              help="Override the token budget for this run.")
@click.option("--interactive", "-i", is_flag=True, default=False,
              help="Refine the objective through the interview even when --objective is given.")
@click.option("--mode", type=click.Choice(["targeted", "exploratory"]), required=False,
              help="Force the investigation mode. Omit to classify automatically "
                   "(the interview classifies; a direct --objective is auto-classified).")
def main(objective: str, resume: str, budget: int, interactive: bool, mode: str):
    """Gleanix 8.0 - Investigation Loop Engine"""
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")

    console.print("[bold cyan]====================================================[/bold cyan]")
    console.print("[bold white]   Gleanix 8.0 - Investigation Loop Engine   [/bold white]")
    console.print("[bold cyan]====================================================[/bold cyan]\n")

    brief = None
    # Pre-investigation interview: explicitly requested, or no objective given.
    if not resume and (interactive or not objective):
        from agent.interviewer import Interviewer
        brief = asyncio.run(Interviewer().interview(seed=objective or ""))
        if brief is None:
            console.print("[yellow]未设定调查目标,退出。[/yellow]")
            sys.exit(0)
        objective = brief["objective"]

    if not objective and not resume:
        console.print("[yellow]Provide --objective, run without arguments for the interview, "
                      "or --resume <run_id>.[/yellow]")
        sys.exit(1)

    # Resolve the mode for a NEW run. Explicit --mode wins. Otherwise: the
    # interview already classified (brief carries a mode); but a DIRECT --objective
    # with no interview would silently default to targeted, so auto-classify it.
    effective_mode = mode
    if not resume and not effective_mode and objective and brief is None:
        from agent.interviewer import classify_mode
        effective_mode = asyncio.run(classify_mode(objective))
        console.print(f"[dim]自动判定调查模式: {effective_mode}[/dim]")

    try:
        report = asyncio.run(run_deep_search(
            objective=objective or "",
            resume_run_id=resume,
            token_budget=budget,
            brief=brief,
            mode=effective_mode,
        ))
        console.print("\n[bold green]====================================================[/bold green]")
        console.print("[bold white]                 MISSION COMPLETE                 [/bold white]")
        console.print("[bold green]====================================================[/bold green]\n")
        console.print(report)
    except KeyboardInterrupt:
        console.print("\n[yellow]Aborted by user. State is checkpointed — "
                      "resume with --resume <run_id>.[/yellow]")
        sys.exit(0)
    except Exception as e:
        console.print(f"\n[bold red]Fatal error: {e}[/bold red]")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
