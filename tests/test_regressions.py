from typing import Any, Callable, Dict
import pytest

import core.scenario
from core.swarm import SwarmManager


def run(text: str) -> Dict[str, Any]:
    return SwarmManager().run_full_scenario(text)


@pytest.mark.xfail(strict=True, reason="phase 2")
def test_unicode_zones() -> None:
    text = "Üç bölgede 400 yaralı: Kadıköy (200), Şişli (120), Beşiktaş (80)."
    res = run(text)
    triage_zones = res.get("triage", {}).get("zones", {})
    assert triage_zones == {"Kadıköy": 200, "Şişli": 120, "Beşiktaş": 80}


@pytest.mark.xfail(strict=True, reason="phase 2")
def test_no_zones_is_error() -> None:
    res = run("A wildfire injured several people.")
    assert "error" in res
    triage_zones = res.get("triage", {}).get("zones", {})
    assert "unknown" not in triage_zones


@pytest.mark.xfail(strict=True, reason="phase 2")
def test_zone_name_not_stolen() -> None:
    text = (
        "TORNADO: EF4 tornado hit Dallas, Texas. Estimated 300 casualties "
        "across 2 zones: Marina (180), Downtown (120). I-35 blocked."
    )
    res = run(text)
    routes = res.get("payload", {}).get("routes", [])
    assert routes
    for route in routes:
        assert not (route.get("distance_km", 0) > 100 and route.get("status") == "ok")


@pytest.mark.xfail(strict=True, reason="phase 2")
def test_passing_mention_does_not_pick_preset() -> None:
    text = (
        "A major fire broke out in London today near Camden Market. "
        "Firefighters from across London responded, drawing on lessons from Mumbai."
    )
    assert core.scenario.detect_scenario_name(text) is None


@pytest.mark.xfail(strict=True, reason="phase 2")
def test_unknown_city_has_no_fake_pins() -> None:
    text = "Severe flooding in Lagos, Nigeria affecting Victoria Island and Ikeja."
    assert core.scenario.zone_coords_for_scenario(text) == {}


@pytest.mark.xfail(strict=True, reason="phase 2")
def test_llm_cannot_override_eta(
    mock_llm: Callable[[Callable[..., Any]], None],
) -> None:
    def fake_chat_json(system: str, user: str, **kwargs: Any) -> Dict[str, Any]:
        if "routing" in system.lower() or "route" in system.lower():
            return {
                "routes": [
                    {
                        "zone": "Dharavi",
                        "eta_minutes": 2,
                        "distance_km": 1.0,
                        "status": "ok",
                    }
                ]
            }
        return {}

    mock_llm(fake_chat_json)
    mumbai_text = core.scenario.SCENARIOS["Mumbai Earthquake"]
    res = run(mumbai_text)
    routes = res.get("routing", {}).get("routes", [])
    dharavi_routes = [r for r in routes if r.get("zone") == "Dharavi"]
    assert dharavi_routes
    assert dharavi_routes[0].get("eta_minutes") != 2


@pytest.mark.xfail(strict=True, reason="phase 3")
def test_malformed_triage_stops_pipeline(
    mock_llm: Callable[[Callable[..., Any]], None],
) -> None:
    def fake_chat_json(system: str, user: str, **kwargs: Any) -> Dict[str, Any]:
        if "triage" in system.lower():
            return {"estimated_total": None, "zones": {}}
        return {}

    mock_llm(fake_chat_json)
    res = run(core.scenario.SCENARIOS["Mumbai Earthquake"])
    assert "error" in res
    assert not res.get("comms")


@pytest.mark.xfail(strict=True, reason="phase 3")
def test_breakdown_must_sum(
    mock_llm: Callable[[Callable[..., Any]], None],
) -> None:
    def fake_chat_json(system: str, user: str, **kwargs: Any) -> Dict[str, Any]:
        if "triage" in system.lower():
            return {
                "estimated_total": 200,
                "zones": {"Dharavi": 200},
                "breakdown": {
                    "Dharavi": {"Critical": 500, "Serious": 0, "Minor": 0}
                },
            }
        return {}

    mock_llm(fake_chat_json)
    res = run(core.scenario.SCENARIOS["Mumbai Earthquake"])
    verifier = res.get("verifier", {})
    assert verifier.get("issues")
    assert verifier.get("approved") is False


@pytest.mark.xfail(strict=True, reason="phase 6")
def test_pdf_survives_markup() -> None:
    report_export = pytest.importorskip("core.report_export")
    out = report_export.generate_report_bytes({"summary": "Fire & rescue <b>unit"})
    assert isinstance(out, bytes)


@pytest.mark.xfail(strict=True, reason="phase 6")
def test_html_report_escapes(monkeypatch: pytest.MonkeyPatch) -> None:
    report_export = pytest.importorskip("core.report_export")
    monkeypatch.setattr(report_export, "HAS_REPORTLAB", False, raising=False)
    payload = "<img src=x onerror=alert(1)>"
    out = report_export.generate_report_bytes({"summary": payload})
    text = out.decode("utf-8", errors="replace") if isinstance(out, bytes) else str(out)
    assert payload not in text
