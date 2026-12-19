from typing import Any, Dict
from core.inventory import Inventory
from core.validators import validate_all


def _base_valid() -> tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any], Dict[str, Any], str]:
    situation = {"summary": "100 casualties in ZoneA."}
    plan = {
        "triage": {
            "zones": {
                "ZoneA": {
                    "estimated_total": 100,
                    "breakdown": {"Critical": 10, "Serious": 30, "Minor": 60},
                }
            }
        },
        "task_assignments": [{"zone": "ZoneA", "est_total": 100}],
    }
    allocations = {
        "allocations": [
            {
                "zone": "ZoneA",
                "estimated_total": 100,
                "ambulances": 5,
                "medical_teams": 10,
                "shelters": 2,
            }
        ]
    }
    routes = {
        "routes": [
            {
                "zone": "ZoneA",
                "eta_minutes": 15,
                "implied_speed_kmh": 30.0,
                "status": "ok",
            }
        ]
    }
    return situation, plan, allocations, routes, "100 casualties in ZoneA."


def test_valid_passes_cleanly() -> None:
    sit, plan, alloc, routes, text = _base_valid()
    issues = validate_all(sit, plan, alloc, routes, Inventory(ambulances=10, medical_teams=20, shelters=5), text)
    assert issues == []


def test_casualty_total_mismatch_blocks() -> None:
    sit, plan, alloc, routes, _ = _base_valid()
    issues = validate_all(sit, plan, alloc, routes, None, "200 casualties in ZoneA.")
    assert any(i.severity == "block" and i.code == "casualty_total_mismatch" for i in issues)


def test_casualty_total_missing_warns() -> None:
    sit, plan, alloc, routes, _ = _base_valid()
    sit["summary"] = "Earthquake in ZoneA."
    issues = validate_all(sit, plan, alloc, routes, None, "Earthquake in ZoneA.")
    assert any(i.severity == "warn" and i.code == "casualty_total_missing" for i in issues)


def test_breakdown_sum_mismatch_blocks() -> None:
    sit, plan, alloc, routes, text = _base_valid()
    plan["triage"]["zones"]["ZoneA"]["breakdown"]["Critical"] = 50
    issues = validate_all(sit, plan, alloc, routes, None, text)
    assert any(i.severity == "block" and i.code == "breakdown_sum_mismatch" for i in issues)


def test_zone_set_mismatch_blocks() -> None:
    sit, plan, alloc, routes, text = _base_valid()
    routes["routes"] = []
    issues = validate_all(sit, plan, alloc, routes, None, text)
    assert any(i.severity == "block" and i.code == "zone_set_mismatch" for i in issues)


def test_missing_minimum_resources_blocks() -> None:
    sit, plan, alloc, routes, text = _base_valid()
    alloc["allocations"][0]["ambulances"] = 0
    issues = validate_all(sit, plan, alloc, routes, None, text)
    assert any(i.severity == "block" and i.code == "missing_minimum_resources" for i in issues)


def test_inventory_exceeded_blocks() -> None:
    sit, plan, alloc, routes, text = _base_valid()
    issues = validate_all(sit, plan, alloc, routes, Inventory(ambulances=2, medical_teams=20, shelters=5), text)
    assert any(i.severity == "block" and i.code == "inventory_exceeded_ambulances" for i in issues)


def test_ambulance_overallocation_warns() -> None:
    sit, plan, alloc, routes, text = _base_valid()
    alloc["allocations"][0]["ambulances"] = 50
    issues = validate_all(sit, plan, alloc, routes, None, text)
    assert any(i.severity == "warn" and i.code == "ambulance_overallocation" for i in issues)


def test_route_blocked_blocks_and_unlocated_warns() -> None:
    sit, plan, alloc, routes, text = _base_valid()
    routes["routes"][0]["status"] = "blocked"
    issues = validate_all(sit, plan, alloc, routes, None, text)
    assert any(i.severity == "block" and i.code == "route_blocked" for i in issues)

    routes["routes"][0]["status"] = "unlocated"
    routes["routes"][0]["eta_minutes"] = None
    routes["routes"][0]["implied_speed_kmh"] = 120.0
    issues2 = validate_all(sit, plan, alloc, routes, None, text)
    codes = {i.code for i in issues2}
    assert "route_unlocated" in codes
    assert "route_eta_missing" in codes
    assert "route_speed_outlier" in codes
