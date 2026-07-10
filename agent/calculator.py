# -*- coding: utf-8 -*-
"""
Quantitative calculation tool for the Director.

Rationale: LLM mental arithmetic is unreliable; every load-bearing number
(ROI, growth rates, unit economics, sensitivity ranges) must be computed by
real Python and the code kept as an audit trail in the workspace.

Scope & security: this tool is available ONLY to the Director (whose inputs
are researcher summaries), never to research subagents that ingest raw
untrusted web pages. Execution is a separate python process with a hard
timeout and no shell.
"""
import asyncio
import subprocess
import sys
import time
from pathlib import Path

import config


def _sync_run(code: str, timeout: int) -> str:
    res = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True, text=True, timeout=timeout,
    )
    out = (res.stdout or "").strip()
    err = (res.stderr or "").strip()
    parts = []
    if out:
        parts.append(f"STDOUT:\n{out[:8000]}")
    if err:
        parts.append(f"STDERR:\n{err[:2000]}")
    if not parts:
        parts.append("[NO OUTPUT] The code ran but printed nothing. Add print() for every result.")
    return "\n".join(parts)


async def run_calculation(code: str, purpose: str, workspace: Path = None) -> str:
    """Execute Python code in a subprocess; archive it for auditability."""
    if not code.strip():
        return "[ERROR] Empty code."
    # Audit trail: every calculation is preserved alongside the run.
    if workspace is not None:
        try:
            calc_dir = workspace / "calculations"
            calc_dir.mkdir(parents=True, exist_ok=True)
            fname = calc_dir / f"calc_{int(time.time() * 1000)}.py"
            fname.write_text(f"# purpose: {purpose}\n{code}", encoding="utf-8")
        except Exception:
            pass  # archiving must never block the calculation itself
    try:
        return await asyncio.to_thread(_sync_run, code, config.CALC_TIMEOUT)
    except subprocess.TimeoutExpired:
        return f"[ERROR] Calculation timed out after {config.CALC_TIMEOUT}s."
    except Exception as e:
        return f"[ERROR] Calculation failed to execute: {e}"
