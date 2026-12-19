"""SQLite persistence for CrisisSwarm runs, steps, approvals, and events."""
from __future__ import annotations

# Note: Streamlit Community Cloud has an ephemeral disk; production should use Postgres.

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import settings


def _db_path() -> Path:
    data_dir = Path(os.environ.get("DATA_DIR") or getattr(settings, "DATA_DIR", "./data"))
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "crisisswarm.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(_db_path()))
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY,
            created_at TEXT,
            scenario_sha256 TEXT,
            scenario_text TEXT,
            status TEXT
        );
        CREATE TABLE IF NOT EXISTS steps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT,
            agent TEXT,
            output_json TEXT,
            llm_used INTEGER,
            degraded INTEGER,
            model_used TEXT,
            latency_ms INTEGER
        );
        CREATE TABLE IF NOT EXISTS approvals (
            run_id TEXT,
            operator TEXT,
            decided_at TEXT,
            decision TEXT,
            plan_hash TEXT,
            note TEXT
        );
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT,
            ts TEXT,
            level TEXT,
            message TEXT
        );
        """
    )
    return conn


def create_run(run_id: str, scenario_text: str, status: str = "running") -> None:
    sha = hashlib.sha256((scenario_text or "").encode("utf-8")).hexdigest()
    store_text = getattr(settings, "STORE_SCENARIO_TEXT", True)
    stored_text = scenario_text if store_text else ""
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO runs (id, created_at, scenario_sha256, scenario_text, status) VALUES (?, ?, ?, ?, ?)",
            (run_id, now, sha, stored_text, status),
        )


def save_step(run_id: str, agent: str, output: Dict[str, Any]) -> None:
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO steps (run_id, agent, output_json, llm_used, degraded, model_used, latency_ms)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                agent,
                json.dumps(output, default=str),
                1 if output.get("llm_used") else 0,
                1 if output.get("degraded") else 0,
                str(output.get("model_used") or "offline"),
                int(output.get("latency_ms") or 0),
            ),
        )


def save_approval(record: Dict[str, Any]) -> None:
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO approvals (run_id, operator, decided_at, decision, plan_hash, note)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                record.get("run_id", ""),
                record.get("operator", ""),
                record.get("decided_at", ""),
                record.get("decision", ""),
                record.get("plan_hash", ""),
                record.get("note", ""),
            ),
        )


def set_status(run_id: str, status: str) -> None:
    with _connect() as conn:
        conn.execute("UPDATE runs SET status = ? WHERE id = ?", (status, run_id))


def list_runs(limit: int = 20) -> List[Dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, created_at, scenario_sha256, scenario_text, status FROM runs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def load_run(run_id: str) -> Optional[Dict[str, Any]]:
    with _connect() as conn:
        run_row = conn.execute(
            "SELECT id, created_at, scenario_sha256, scenario_text, status FROM runs WHERE id = ?",
            (run_id,),
        ).fetchone()
        if not run_row:
            return None
        step_rows = conn.execute(
            "SELECT agent, output_json, llm_used, degraded, model_used, latency_ms FROM steps WHERE run_id = ? ORDER BY id ASC",
            (run_id,),
        ).fetchall()
        app_rows = conn.execute(
            "SELECT run_id, operator, decided_at, decision, plan_hash, note FROM approvals WHERE run_id = ?",
            (run_id,),
        ).fetchall()
    steps = []
    for s in step_rows:
        d = dict(s)
        try:
            d["output"] = json.loads(d.pop("output_json") or "{}")
        except Exception:
            d["output"] = {}
        steps.append(d)
    return {
        "run": dict(run_row),
        "steps": steps,
        "approvals": [dict(a) for a in app_rows],
    }
