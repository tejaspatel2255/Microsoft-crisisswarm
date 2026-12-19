import pytest

from core.swarm import SwarmManager


@pytest.mark.parametrize(
    "text",
    [
        "Üç bölgede 400 yaralı: Kadıköy (200), Şişli (120), Beşiktaş (80).",
        "TORNADO: EF4 tornado hit Dallas, Texas. Estimated 300 casualties across 2 zones: Marina (180), Downtown (120). I-35 blocked.",
        "Severe flooding in Lagos, Nigeria affecting Victoria Island (50) and Ikeja (40).",
        "A major fire broke out in London near Camden Market (30), drawing on lessons from Mumbai.",
    ],
)
def test_custom_scenarios_never_invent_coords_or_etas(text: str) -> None:
    out = SwarmManager().run_full_scenario(text)
    if "error" in out:
        return
    payload = out.get("report", {}).get("payload", {})
    for r in payload.get("routes", []):
        assert r.get("status") == "unlocated"
        assert r.get("distance_km") is None
        assert r.get("eta_minutes") is None
