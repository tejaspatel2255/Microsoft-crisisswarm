import pytest
from pydantic import ValidationError

from core.schemas import (
    CommsEntry,
    TriageOut,
    TriageZone,
    Breakdown,
)


def test_breakdown_sum_mismatch_rejected() -> None:
    with pytest.raises(ValidationError):
        TriageZone(
            estimated_total=100,
            breakdown=Breakdown(Critical=10, Serious=20, Minor=30),
        )


def test_negative_number_rejected() -> None:
    with pytest.raises(ValidationError):
        Breakdown(Critical=-1, Serious=5, Minor=5)


def test_bad_recipient_type_rejected() -> None:
    with pytest.raises(ValidationError):
        CommsEntry(recipient_type="press", message="Alert")  # type: ignore[arg-type]


def test_valid_sample_accepted() -> None:
    triage = TriageOut(
        narrative="Triage complete.",
        zones={
            "Dharavi": TriageZone(
                estimated_total=100,
                breakdown=Breakdown(Critical=10, Serious=30, Minor=60),
                notes="High density",
            )
        },
    )
    assert triage.zones["Dharavi"].estimated_total == 100
