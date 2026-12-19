"""Deterministic rule-based validators for CrisisSwarm outputs."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Optional, Set

from core.inventory import Inventory


@dataclass
class Issue:
    severity: Literal["block", "warn"]
    code: str
    message: str


_CASUALTY_RE = re.compile(r"(\d+)\s+casualties", re.IGNORECASE)


def validate_all(
    situation: Dict[str, Any],
    plan: Dict[str, Any],
    allocations: Dict[str, Any],
    routes: Dict[str, Any],
    inventory: Optional[Inventory] = None,
    scenario_text: str = "",
) -> List[Issue]:
    """Run deterministic safety and consistency checks across all agent outputs."""
    issues: List[Issue] = []

    triage = plan.get("triage") or {}
    triage_zones: Dict[str, Any] = triage.get("zones") or {}
    task_assignments: List[Dict[str, Any]] = plan.get("task_assignments") or []
    alloc_list: List[Dict[str, Any]] = allocations.get("allocations") or []
    route_list: List[Dict[str, Any]] = routes.get("routes") or []

    # 1. Sum of triage casualties vs scenario text total
    text_source = scenario_text or str(situation.get("summary") or "")
    triage_total = sum(
        int(z.get("estimated_total", 0))
        for z in triage_zones.values()
        if isinstance(z, dict)
    )
    m = _CASUALTY_RE.search(text_source)
    if m:
        stated_total = int(m.group(1))
        if triage_total != stated_total:
            issues.append(
                Issue(
                    severity="block",
                    code="casualty_total_mismatch",
                    message=(
                        f"Triage casualty sum ({triage_total}) does not match "
                        f"scenario stated total ({stated_total})."
                    ),
                )
            )
    else:
        issues.append(
            Issue(
                severity="warn",
                code="casualty_total_missing",
                message="Scenario text states no explicit total casualties.",
            )
        )

    # 2. Every zone breakdown sums to estimated_total
    for zone, info in triage_zones.items():
        if not isinstance(info, dict):
            continue
        est = int(info.get("estimated_total", 0))
        br = info.get("breakdown") or {}
        br_sum = (
            int(br.get("Critical", 0))
            + int(br.get("Serious", 0))
            + int(br.get("Minor", 0))
        )
        if br_sum != est:
            issues.append(
                Issue(
                    severity="block",
                    code="breakdown_sum_mismatch",
                    message=(
                        f"Zone '{zone}' breakdown sum ({br_sum}) does not equal "
                        f"estimated_total ({est})."
                    ),
                )
            )

    # 3. Zone name sets identical across triage, task_assignments, allocations, routes
    triage_set: Set[str] = set(triage_zones.keys())
    assign_set: Set[str] = {a.get("zone") for a in task_assignments if a.get("zone")}
    alloc_set: Set[str] = {a.get("zone") for a in alloc_list if a.get("zone")}
    route_set: Set[str] = {r.get("zone") for r in route_list if r.get("zone")}
    if not (triage_set == assign_set == alloc_set == route_set):
        issues.append(
            Issue(
                severity="block",
                code="zone_set_mismatch",
                message=(
                    f"Zone sets differ — triage={sorted(triage_set)}, "
                    f"assignments={sorted(assign_set)}, "
                    f"allocations={sorted(alloc_set)}, "
                    f"routes={sorted(route_set)}."
                ),
            )
        )

    # 4. Every zone with casualties has ambulances >= 1 and medical_teams >= 1
    alloc_by_zone = {a.get("zone"): a for a in alloc_list if a.get("zone")}
    for zone, info in triage_zones.items():
        if not isinstance(info, dict):
            continue
        est = int(info.get("estimated_total", 0))
        if est > 0:
            alloc = alloc_by_zone.get(zone, {})
            if int(alloc.get("ambulances", 0)) < 1 or int(alloc.get("medical_teams", 0)) < 1:
                issues.append(
                    Issue(
                        severity="block",
                        code="missing_minimum_resources",
                        message=(
                            f"Zone '{zone}' has {est} casualties but fewer than "
                            f"1 ambulance or 1 medical team."
                        ),
                    )
                )

    # 5. Total allocated <= inventory when inventory value is not None
    if inventory is not None:
        total_amb = sum(int(a.get("ambulances", 0)) for a in alloc_list)
        total_med = sum(int(a.get("medical_teams", 0)) for a in alloc_list)
        total_shl = sum(int(a.get("shelters", 0)) for a in alloc_list)
        if inventory.ambulances is not None and total_amb > inventory.ambulances:
            issues.append(
                Issue(
                    severity="block",
                    code="inventory_exceeded_ambulances",
                    message=f"Allocated ambulances ({total_amb}) exceed inventory ({inventory.ambulances}).",
                )
            )
        if inventory.medical_teams is not None and total_med > inventory.medical_teams:
            issues.append(
                Issue(
                    severity="block",
                    code="inventory_exceeded_medical_teams",
                    message=f"Allocated medical teams ({total_med}) exceed inventory ({inventory.medical_teams}).",
                )
            )
        if inventory.shelters is not None and total_shl > inventory.shelters:
            issues.append(
                Issue(
                    severity="block",
                    code="inventory_exceeded_shelters",
                    message=f"Allocated shelters ({total_shl}) exceed inventory ({inventory.shelters}).",
                )
            )

    # 6. Over-allocation warning: ambulances > ceil((Critical + Serious) / 2)
    for alloc in alloc_list:
        zone = alloc.get("zone")
        info = triage_zones.get(zone, {}) if zone else {}
        br = info.get("breakdown") or {}
        crit_ser = int(br.get("Critical", 0)) + int(br.get("Serious", 0))
        max_needed = math.ceil(crit_ser / 2) if crit_ser > 0 else 0
        amb = int(alloc.get("ambulances", 0))
        if crit_ser > 0 and amb > max_needed:
            issues.append(
                Issue(
                    severity="warn",
                    code="ambulance_overallocation",
                    message=(
                        f"Zone '{zone}' allocated {amb} ambulances, exceeding "
                        f"ceil((Critical+Serious)/2) = {max_needed}."
                    ),
                )
            )

    # 7. Routes checks
    for r in route_list:
        zone = r.get("zone", "unknown")
        status = r.get("status")
        if status == "blocked":
            issues.append(
                Issue(
                    severity="block",
                    code="route_blocked",
                    message=f"Route to '{zone}' is blocked.",
                )
            )
        elif status == "unlocated":
            issues.append(
                Issue(
                    severity="warn",
                    code="route_unlocated",
                    message=f"Route to '{zone}' is unlocated.",
                )
            )
        eta = r.get("eta_minutes")
        speed = r.get("implied_speed_kmh")
        if eta is None:
            issues.append(
                Issue(
                    severity="warn",
                    code="route_eta_missing",
                    message=f"Route to '{zone}' is missing eta_minutes.",
                )
            )
        if speed is not None and (speed < 5 or speed > 90):
            issues.append(
                Issue(
                    severity="warn",
                    code="route_speed_outlier",
                    message=f"Route to '{zone}' implied_speed_kmh ({speed}) is outside 5..90 km/h.",
                )
            )

    return issues
