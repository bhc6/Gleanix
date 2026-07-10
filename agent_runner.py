# -*- coding: utf-8 -*-
"""
DEPRECATED compatibility shim.

The old multi-MCP orchestrator was replaced in Deep Search 7.0 by
agent/orchestrator.py. This shim keeps old call sites working.
"""
import asyncio
import sys

from agent.orchestrator import run_deep_search


async def run_advanced_agent(objective: str = "", resume_task_id: str = None,
                             task_name: str = None, objective_metadata: dict = None) -> str:
    """Legacy entry point. `task_name` and `objective_metadata` are ignored."""
    return await run_deep_search(objective=objective, resume_run_id=resume_task_id)


if __name__ == "__main__":
    obj = sys.argv[1] if len(sys.argv) > 1 else ""
    if not obj:
        print('Usage: python agent_runner.py "<objective>"  (or use main.py)')
        sys.exit(1)
    asyncio.run(run_advanced_agent(obj))
