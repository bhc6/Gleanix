# -*- coding: utf-8 -*-
# (schema v8.1: +north-star answer on runs, +kind/premises on hypotheses)
"""
SQLite-backed run state.

Replaces the old JSON-file StateManager / evidence board, which suffered from:
  - task_id collisions (second-resolution timestamps under concurrency)
  - read-modify-write races on evidence_board.json and the knowledge graph
  - broken resume (checkpoints were loaded then overwritten)

A single connection guarded by a threading.Lock is plenty here: writes are
small and infrequent relative to LLM/network latency.
"""
import json
import sqlite3
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id                TEXT PRIMARY KEY,
    objective         TEXT NOT NULL,
    status            TEXT NOT NULL DEFAULT 'planning',   -- planning|researching|verifying|synthesizing|qa|done|failed
    report_path       TEXT,
    tokens_used       INTEGER DEFAULT 0,
    -- Investigation mode: 'targeted' (crisp question → anchor hard) or
    -- 'exploratory' (fuzzy goal → heuristic exploration, north star is a
    -- working MAP rather than a single forced answer).
    mode              TEXT NOT NULL DEFAULT 'targeted',
    -- NORTH STAR: the director's running best answer to the CENTRAL question, so
    -- the main line stays anchored and exploration cannot quietly drift off-task.
    current_answer    TEXT,
    answer_confidence REAL,
    answer_gaps       TEXT,
    answer_updated_at TEXT,
    -- Evidence-ledger size when the north star was last updated, so the board
    -- can flag a stale thesis (ledger moved a lot, answer didn't).
    answer_updated_evidence_n INTEGER DEFAULT 0,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id     TEXT NOT NULL REFERENCES runs(id),
    question   TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'pending',      -- pending|running|done|failed|skipped
    kind       TEXT NOT NULL DEFAULT 'planned',      -- planned|followup
    wave       INTEGER NOT NULL DEFAULT 1,
    result     TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evidence (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id       TEXT NOT NULL REFERENCES runs(id),
    task_id      INTEGER REFERENCES tasks(id),
    claim        TEXT NOT NULL,
    source_url   TEXT NOT NULL,
    quote        TEXT,
    verification TEXT NOT NULL DEFAULT 'unverified', -- unverified|supported|not_found|contradicted|unreachable
    note         TEXT,
    created_at   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hypotheses (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id     TEXT NOT NULL REFERENCES runs(id),
    statement  TEXT NOT NULL,
    axis       TEXT NOT NULL DEFAULT 'structural',  -- quant|human|structural
    confidence REAL,                                 -- 0..1, NULL for blanks
    rationale  TEXT,
    status     TEXT NOT NULL DEFAULT 'open',         -- open|supported|refuted|blank
    -- REASONING as a first-class citizen: is this belief directly OBSERVED (from a
    -- source) or INFERRED (concluded by reasoning)? premises records what an inferred
    -- belief rests on, so the reasoning chain is auditable, not just the citations.
    kind       TEXT NOT NULL DEFAULT 'inferred',     -- observed|inferred
    premises   TEXT,                                 -- what this rests on (evidence ids / other #ids / world-model)
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hypothesis_events (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id        TEXT NOT NULL,
    hypothesis_id INTEGER NOT NULL,
    confidence    REAL,
    status        TEXT,
    ts            TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id  TEXT,
    task_id INTEGER,
    ts      TEXT NOT NULL,
    kind    TEXT NOT NULL,
    detail  TEXT
);
CREATE TABLE IF NOT EXISTS steering (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      TEXT NOT NULL,
    message     TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    consumed_at TEXT                                 -- NULL until the director reads it
);
"""


def _now() -> str:
    return datetime.now().isoformat(sep=" ", timespec="seconds")


class Store:
    def __init__(self, db_path):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        # timeout: the live board opens a SECOND connection and polls every 2s;
        # WAL lets that reader run concurrently with the engine's writes instead
        # of racing for a lock. Without this a trivial write can die on
        # 'database is locked' mid-run.
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=30)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            try:
                self._conn.execute("PRAGMA journal_mode=WAL")
                self._conn.execute("PRAGMA busy_timeout=30000")
            except sqlite3.Error:
                pass  # a read-only or exotic FS may reject WAL; fall back silently
            self._conn.executescript(_SCHEMA)
            self._migrate()
            self._conn.commit()

    def _migrate(self):
        """Add columns introduced after a DB was first created (SQLite ADD COLUMN
        is cheap and safe). Keeps existing data/deep_search.db usable."""
        adds = {
            "runs": (("current_answer", "TEXT"), ("answer_confidence", "REAL"),
                     ("answer_gaps", "TEXT"), ("answer_updated_at", "TEXT"),
                     ("mode", "TEXT NOT NULL DEFAULT 'targeted'"),
                     ("answer_updated_evidence_n", "INTEGER DEFAULT 0")),
            "hypotheses": (("kind", "TEXT NOT NULL DEFAULT 'inferred'"), ("premises", "TEXT")),
        }
        for table, columns in adds.items():
            cols = {r["name"] for r in self._conn.execute(f"PRAGMA table_info({table})")}
            for name, decl in columns:
                if name not in cols:
                    self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")

    def _exec(self, sql, params=()):
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def _query(self, sql, params=()):
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    # ---------------- runs ----------------
    def create_run(self, objective: str, mode: str = "targeted") -> str:
        run_id = f"run_{int(time.time())}_{uuid.uuid4().hex[:6]}"
        now = _now()
        mode = mode if mode in ("targeted", "exploratory") else "targeted"
        self._exec(
            "INSERT INTO runs (id, objective, status, mode, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?)",
            (run_id, objective, "planning", mode, now, now),
        )
        return run_id

    def set_mode(self, run_id: str, mode: str):
        """Switch investigation mode mid-run (Director may override the initial
        classification once it understands the objective)."""
        if mode not in ("targeted", "exploratory"):
            return
        self._exec("UPDATE runs SET mode=?, updated_at=? WHERE id=?",
                   (mode, _now(), run_id))

    def get_run(self, run_id: str):
        rows = self._query("SELECT * FROM runs WHERE id = ?", (run_id,))
        return dict(rows[0]) if rows else None

    def set_answer(self, run_id: str, answer: str, confidence: float = None, gaps: str = None):
        """Update the run's running best answer to the central question (north
        star). Also snapshots the current evidence-ledger size, so the state
        board can tell how much the ledger has moved since this thesis was set."""
        self._exec(
            "UPDATE runs SET current_answer=?, answer_confidence=?, answer_gaps=?, "
            "answer_updated_at=?, "
            "answer_updated_evidence_n=(SELECT COUNT(*) FROM evidence WHERE run_id=?), "
            "updated_at=? WHERE id=?",
            (answer, confidence, gaps, _now(), run_id, _now(), run_id),
        )

    def set_run_status(self, run_id: str, status: str, report_path: str = None, tokens_used: int = None):
        sets, params = ["status = ?", "updated_at = ?"], [status, _now()]
        if report_path is not None:
            sets.append("report_path = ?")
            params.append(report_path)
        if tokens_used is not None:
            sets.append("tokens_used = ?")
            params.append(tokens_used)
        params.append(run_id)
        self._exec(f"UPDATE runs SET {', '.join(sets)} WHERE id = ?", params)

    # ---------------- tasks ----------------
    def add_task(self, run_id: str, question: str, kind: str = "planned", wave: int = 1) -> int:
        now = _now()
        cur = self._exec(
            "INSERT INTO tasks (run_id, question, kind, wave, created_at, updated_at) VALUES (?,?,?,?,?,?)",
            (run_id, question, kind, wave, now, now),
        )
        return cur.lastrowid

    def list_tasks(self, run_id: str, statuses: list = None) -> list:
        if statuses:
            marks = ",".join("?" * len(statuses))
            rows = self._query(
                f"SELECT * FROM tasks WHERE run_id = ? AND status IN ({marks}) ORDER BY id",
                (run_id, *statuses),
            )
        else:
            rows = self._query("SELECT * FROM tasks WHERE run_id = ? ORDER BY id", (run_id,))
        return [dict(r) for r in rows]

    def set_task(self, task_id: int, status: str, result: str = None):
        if result is not None:
            self._exec(
                "UPDATE tasks SET status = ?, result = ?, updated_at = ? WHERE id = ?",
                (status, result, _now(), task_id),
            )
        else:
            self._exec(
                "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
                (status, _now(), task_id),
            )

    # ---------------- evidence ----------------
    def add_evidence(self, run_id: str, task_id: int, claim: str, source_url: str, quote: str = None) -> int:
        cur = self._exec(
            "INSERT INTO evidence (run_id, task_id, claim, source_url, quote, created_at) VALUES (?,?,?,?,?,?)",
            (run_id, task_id, claim, source_url, quote, _now()),
        )
        return cur.lastrowid

    def list_evidence(self, run_id: str) -> list:
        return [dict(r) for r in self._query(
            "SELECT * FROM evidence WHERE run_id = ? ORDER BY id", (run_id,))]

    def set_evidence_verification(self, evidence_id: int, verification: str, note: str = None):
        self._exec(
            "UPDATE evidence SET verification = ?, note = ? WHERE id = ?",
            (verification, note, evidence_id),
        )

    def verification_stats(self, run_id: str) -> dict:
        rows = self._query(
            "SELECT verification, COUNT(*) AS n FROM evidence WHERE run_id = ? GROUP BY verification",
            (run_id,),
        )
        stats = {r["verification"]: r["n"] for r in rows}
        stats["total"] = sum(stats.values())
        return stats

    # ---------------- hypotheses ----------------
    # (dedup guard prevents the model re-stating an existing hypothesis as new)
    @staticmethod
    def _norm_statement(s: str) -> str:
        """Normalize a hypothesis statement for duplicate detection."""
        return " ".join((s or "").split()).casefold()

    def upsert_hypothesis(self, run_id: str, statement: str, axis: str = "structural",
                          confidence: float = None, rationale: str = None,
                          status: str = "open", hypothesis_id: int = None,
                          kind: str = "inferred", premises: str = None) -> int:
        now = _now()
        # Guard against the model re-stating an existing hypothesis as a "new" one
        # instead of updating it by id: if the statement matches an existing row in
        # this run, treat it as an update of that row (keeps the ledger clean and the
        # confidence trajectory intact).
        if not hypothesis_id:
            norm = self._norm_statement(statement)
            for r in self._query(
                    "SELECT id, statement FROM hypotheses WHERE run_id = ? ORDER BY id", (run_id,)):
                if self._norm_statement(r["statement"]) == norm:
                    hypothesis_id = r["id"]
                    break
        if hypothesis_id:
            self._exec(
                "UPDATE hypotheses SET statement=?, axis=?, confidence=?, rationale=?, "
                "status=?, kind=?, premises=?, updated_at=? WHERE id=? AND run_id=?",
                (statement, axis, confidence, rationale, status, kind, premises, now,
                 hypothesis_id, run_id),
            )
            self._log_hypothesis_event(run_id, hypothesis_id, confidence, status)
            return hypothesis_id
        cur = self._exec(
            "INSERT INTO hypotheses (run_id, statement, axis, confidence, rationale, status, "
            "kind, premises, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (run_id, statement, axis, confidence, rationale, status, kind, premises, now),
        )
        self._log_hypothesis_event(run_id, cur.lastrowid, confidence, status)
        return cur.lastrowid

    def list_hypotheses(self, run_id: str) -> list:
        return [dict(r) for r in self._query(
            "SELECT * FROM hypotheses WHERE run_id = ? ORDER BY id", (run_id,))]

    def _log_hypothesis_event(self, run_id: str, hypothesis_id: int,
                              confidence, status: str):
        self._exec(
            "INSERT INTO hypothesis_events (run_id, hypothesis_id, confidence, status, ts) "
            "VALUES (?,?,?,?,?)",
            (run_id, hypothesis_id, confidence, status, _now()),
        )

    def list_hypothesis_events(self, run_id: str) -> list:
        return [dict(r) for r in self._query(
            "SELECT * FROM hypothesis_events WHERE run_id = ? ORDER BY id", (run_id,))]

    # ---------------- queries for board / dossier ----------------
    def list_runs(self, limit: int = 100) -> list:
        return [dict(r) for r in self._query(
            "SELECT * FROM runs ORDER BY created_at DESC LIMIT ?", (limit,))]

    def list_audit(self, run_id: str, limit: int = 80) -> list:
        rows = self._query(
            "SELECT * FROM audit WHERE run_id = ? ORDER BY id DESC LIMIT ?", (run_id, limit))
        return [dict(r) for r in reversed(rows)]

    # ---------------- mid-run human steering (optional) ----------------
    def add_steering(self, run_id: str, message: str) -> int:
        cur = self._exec(
            "INSERT INTO steering (run_id, message, created_at) VALUES (?,?,?)",
            (run_id, message, _now()))
        return cur.lastrowid

    def pop_steering(self, run_id: str) -> list:
        """Return unconsumed steering messages and mark them consumed."""
        rows = self._query(
            "SELECT * FROM steering WHERE run_id = ? AND consumed_at IS NULL ORDER BY id",
            (run_id,))
        out = [dict(r) for r in rows]
        if out:
            marks = ",".join("?" * len(out))
            self._exec(f"UPDATE steering SET consumed_at = ? WHERE id IN ({marks})",
                       (_now(), *[r["id"] for r in out]))
        return out

    def list_steering(self, run_id: str) -> list:
        return [dict(r) for r in self._query(
            "SELECT * FROM steering WHERE run_id = ? ORDER BY id", (run_id,))]

    # ---------------- audit ----------------
    def audit(self, run_id: str, kind: str, detail: str, task_id: int = None):
        self._exec(
            "INSERT INTO audit (run_id, task_id, ts, kind, detail) VALUES (?,?,?,?,?)",
            (run_id, task_id, _now(), kind, (detail or "")[:4000]),
        )

    def close(self):
        with self._lock:
            self._conn.close()
