import pytest

from core.scenario import SCENARIOS, zone_coords_for_scenario
from core.swarm import SwarmManager
from core.validators import validate_all


@pytest.mark.parametrize("name,text", list(SCENARIOS.items()))
def test_preset_offline_pipeline(name: str, text: str) -> None:
    out = SwarmManager().run_full_scenario(text)
    assert "error" not in out

    payload = out.get("report", {}).get("payload", {})
    zones = payload.get("zones", {})
    expected_zones = set(zone_coords_for_scenario(text).keys())
    assert set(zones.keys()) == expected_zones

    routes = payload.get("routes", [])
    assert len(routes) == len(expected_zones)
    for r in routes:
        assert r.get("distance_km") is not None
        assert r.get("eta_minutes") is not None

    issues = validate_all(
        situation=out.get("situation", {}),
        plan=out.get("plan", {}),
        allocations=out.get("allocations", {}),
        routes=out.get("routes", {}),
        scenario_text=text,
    )
    assert not any(i.severity == "block" for i in issues)

    for entry in out.get("comms", {}).get("delivery_log", []):
        assert entry.get("status") != "sent"
