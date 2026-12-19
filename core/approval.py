"""Operator approval record and plan hashing for CrisisSwarm."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Literal


def compute_plan_hash(
    plan: Dict[str, Any],
    allocations: Dict[str, Any],
    routes: Dict[str, Any],
) -> str:
    """Return SHA-256 hex digest of the canonicalized plan, allocations, and routes."""
    payload = json.dumps(
        {"plan": plan, "allocations": allocations, "routes": routes},
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass
class ApprovalRecord:
    """Audit record of an operator's approval or rejection decision."""

    run_id: str
    operator: str
    decided_at: str
    decision: Literal["approved", "rejected"]
    plan_hash: str
    note: str = ""

    @classmethod
    def create(
        cls,
        run_id: str,
        operator: str,
        decision: Literal["approved", "rejected"],
        plan: Dict[str, Any],
        allocations: Dict[str, Any],
        routes: Dict[str, Any],
        note: str = "",
    ) -> "ApprovalRecord":
        return cls(
            run_id=run_id,
            operator=operator.strip(),
            decided_at=datetime.now(timezone.utc).isoformat(),
            decision=decision,
            plan_hash=compute_plan_hash(plan, allocations, routes),
            note=note.strip(),
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
