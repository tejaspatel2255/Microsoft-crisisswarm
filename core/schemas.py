"""Typed Pydantic v2 schemas for CrisisSwarm agent outputs."""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


class _BaseSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Breakdown(_BaseSchema):
    Critical: int = Field(ge=0)
    Serious: int = Field(ge=0)
    Minor: int = Field(ge=0)


class TriageZone(_BaseSchema):
    estimated_total: int = Field(ge=0)
    breakdown: Breakdown
    notes: str = ""

    @model_validator(mode="after")
    def _check_breakdown_sum(self) -> "TriageZone":
        total = self.breakdown.Critical + self.breakdown.Serious + self.breakdown.Minor
        if total != self.estimated_total:
            raise ValueError(
                f"breakdown sum ({total}) must equal estimated_total ({self.estimated_total})"
            )
        return self


class TriageOut(_BaseSchema):
    narrative: str
    zones: Dict[str, TriageZone]


class Task(_BaseSchema):
    type: Literal["evacuate", "medical_teams", "shelter", "search_rescue"]
    priority: str
    units: int = Field(ge=0)


class Assignment(_BaseSchema):
    zone: str
    est_total: int = Field(ge=0)
    priority: str
    tasks: List[Task]


class CommanderOut(_BaseSchema):
    narrative: str
    priority_order: List[str]
    task_assignments: List[Assignment]


class Allocation(_BaseSchema):
    zone: str
    estimated_total: int = Field(ge=0)
    ambulances: int = Field(ge=0)
    medical_teams: int = Field(ge=0)
    shelters: int = Field(ge=0)
    water_kits: int = Field(ge=0)
    rationale: str = ""


class ResourceOut(_BaseSchema):
    narrative: str
    allocations: List[Allocation]


class RoutingLLMOut(_BaseSchema):
    narrative: str
    route_order: List[str]
    routes: List[Dict[str, Any]]


class CommsEntry(_BaseSchema):
    recipient_type: Literal["responder", "hospital", "public", "family"]
    message: str = Field(min_length=1)
    contact: Optional[str] = None


class CommsOut(_BaseSchema):
    narrative: str
    delivery_log: List[CommsEntry]


class VerifierOut(_BaseSchema):
    narrative: str
    issues_found: List[str]
    approved: bool
    corrections: List[str]
    confidence_score: int = Field(ge=0, le=100)
