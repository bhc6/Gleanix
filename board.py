# -*- coding: utf-8 -*-
"""
Standalone board launcher — browse live AND historical investigations.

    python board.py [--port 8765]
"""
import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from agent.board import start_board

if __name__ == "__main__":
    port = None
    if "--port" in sys.argv:
        port = int(sys.argv[sys.argv.index("--port") + 1])
    start_board(port=port, daemon=False)
