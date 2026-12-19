from pathlib import Path
import pytest

from core import store


def test_store_create_save_and_load(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    run_id = "run-123"
    store.create_run(run_id, "Mumbai earthquake 450 casualties", status="running")
    store.save_step(run_id, "Situation", {"summary": "ok", "llm_used": False, "latency_ms": 12})
    store.save_step(run_id, "Triage", {"zones": {"Dharavi": 200}, "llm_used": True, "model_used": "groq:m", "latency_ms": 45})
    store.save_approval({
        "run_id": run_id,
        "operator": "Patel",
        "decided_at": "2026-12-20T00:00:00Z",
        "decision": "approved",
        "plan_hash": "abc123",
        "note": "verified",
    })
    store.set_status(run_id, "approved")

    runs = store.list_runs(limit=20)
    assert len(runs) == 1
    assert runs[0]["id"] == run_id
    assert runs[0]["status"] == "approved"

    loaded = store.load_run(run_id)
    assert loaded is not None
    assert len(loaded["steps"]) == 2
    assert loaded["steps"][1]["agent"] == "Triage"
    assert len(loaded["approvals"]) == 1
    assert loaded["approvals"][0]["operator"] == "Patel"
