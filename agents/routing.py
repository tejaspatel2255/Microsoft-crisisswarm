"""Routing Agent — Azure Maps or haversine with Groq prioritization."""
from __future__ import annotations

from typing import List, Dict, Any, Tuple, Optional
import json
import math
import traceback
import urllib.parse
import urllib.request

from config import settings
from core.context import SwarmContext
from core.agent_llm import agent_json_step
from core.geocode import geocode
from core.scenario import (
    origin_for_scenario,
    zone_coords_for_scenario,
)

AGENT_NAME = "Routing"

SYSTEM_MESSAGE = (
    "Routing Agent: Plan responder routes considering blocked roads, "
    "operational corridors, and zone priority."
)

ROUTING_SYSTEM = """You are an emergency route planner. Given situation (blocked/operational routes),
allocations, and task assignments, return JSON:
{
  "narrative": "1-2 sentences on routing strategy",
  "route_order": ["zone names in deployment order"],
  "routes": [
    {
      "zone": "name",
      "eta_minutes": <int>,
      "status": "ok|delayed|blocked",
      "rationale": "why this ETA/status considering road conditions"
    }
  ]
}
Shorter ETA for higher-priority zones. Increase ETA if zone access is blocked or routes are obstructed."""

def _haversine_km(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    R = 6371.0
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def _lookup_zone_coords(
    zone: str,
    scenario_text: str = "",
    situation_location: str = "",
) -> Optional[Tuple[float, float]]:
    # 1. Exact preset scenario coordinates only
    if scenario_text:
        scenario_coords = zone_coords_for_scenario(scenario_text)
        if zone in scenario_coords:
            return scenario_coords[zone]

    # 2. Geocode with situation location
    loc = (situation_location or "").strip()
    query = f"{zone}, {loc}" if loc and loc.lower() != "unknown" else zone
    return geocode(query)


def _estimate_speed_kmh(scenario_text: str) -> float:
    lower = scenario_text.lower()
    if "turkey" in lower or "kahramanmaras" in lower or "türkiye" in lower:
        return 60.0   # rural/highway, large distances
    if "tokyo" in lower or "koto" in lower or "edogawa" in lower:
        return 25.0   # dense urban, flooding slows movement
    if "chennai" in lower or "adyar" in lower or "tambaram" in lower:
        return 35.0   # mid-density coastal city
    if "miami" in lower or "florida" in lower or "hurricane" in lower:
        return 20.0   # storm surge, evacuation traffic
    return 30.0       # default Mumbai / unknown


def _azure_maps_route(
    origin: Tuple[float, float],
    dest: Tuple[float, float],
    api_key: str,
) -> Optional[Dict[str, Any]]:
    """Call Azure Maps Route Directions API. Returns distance_km and eta_minutes or None."""
    query = f"{origin[0]},{origin[1]}:{dest[0]},{dest[1]}"
    params = urllib.parse.urlencode({
        "api-version": "1.0",
        "subscription-key": api_key,
        "query": query,
    })
    url = f"https://atlas.microsoft.com/route/directions/json?{params}"
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        routes = data.get("routes") or []
        if not routes:
            return None
        summary = routes[0].get("summary") or {}
        length_m = summary.get("lengthInMeters", 0)
        travel_s = summary.get("travelTimeInSeconds", 0)
        return {
            "distance_km": round(length_m / 1000.0, 2),
            "eta_minutes": max(1, int(travel_s / 60)),
        }
    except Exception as exc:
        print(f"[Routing] Azure Maps request failed: {exc}")
        return None


def _osrm_route(
    origin: Tuple[float, float],
    dest: Tuple[float, float],
) -> Optional[Dict[str, Any]]:
    """Call public OSRM API for free street routing. Returns distance_km and eta_minutes or None."""
    url = (
        f"https://router.project-osrm.org/route/v1/driving/"
        f"{origin[1]},{origin[0]};{dest[1]},{dest[0]}?overview=false"
    )
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "CrisisSwarm/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        routes = data.get("routes") or []
        if not routes:
            return None
        r0 = routes[0]
        return {
            "distance_km": round(float(r0.get("distance", 0)) / 1000.0, 2),
            "eta_minutes": max(1, int(float(r0.get("duration", 0)) / 60)),
        }
    except Exception:
        return None


def _compute_zone_status(
    zone: str,
    situation: Optional[Dict[str, Any]],
) -> Tuple[str, bool]:
    """Return (status, found_in_situation) from exact zone name match."""
    if not situation:
        return "ok", False
    for z in situation.get("zones", []):
        if isinstance(z, dict) and z.get("name") == zone:
            access = str(z.get("access", "")).lower().strip()
            if access == "blocked":
                return "blocked", True
            if access == "limited":
                return "delayed", True
            return "ok", True
    return "ok", False


def _heuristic_routes(
    task_assignments: List[Dict[str, Any]],
    origin: Optional[Tuple[float, float]],
    scenario_text: str = "",
    situation: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    api_key = (settings.AZURE_MAPS_KEY or "").strip()
    use_azure = bool(api_key and api_key not in ("your_azure_maps_subscription_key_here", "<placeholder>"))
    situation_location = (situation or {}).get("location", "")

    routes = []
    for a in task_assignments:
        zone = a.get("zone") or ""
        if origin is None:
            routes.append({
                "zone": zone,
                "from": None,
                "to": None,
                "distance_km": None,
                "eta_minutes": None,
                "status": "unlocated",
                "rationale": "No dispatch origin provided",
                "routing_engine": "none",
            })
            continue

        coords = _lookup_zone_coords(zone, scenario_text, situation_location)
        if coords:
            azure_result = None
            osrm_result = None
            if use_azure:
                azure_result = _azure_maps_route(origin, coords, api_key)
            else:
                osrm_result = _osrm_route(origin, coords)

            if azure_result:
                distance_km = azure_result["distance_km"]
                eta_min = azure_result["eta_minutes"]
                rationale = "Azure Maps Route API (live road network)."
                engine = "azure_maps"
            elif osrm_result:
                distance_km = osrm_result["distance_km"]
                eta_min = osrm_result["eta_minutes"]
                rationale = "OSRM (OpenStreetMap street network)."
                engine = "osrm"
            else:
                distance_km = round(_haversine_km(origin, coords), 2)
                speed_kmh = _estimate_speed_kmh(scenario_text)
                eta_min = max(5, int((distance_km / speed_kmh) * 60))
                if use_azure:
                    rationale = "Azure Maps failed; straight-line estimate"
                else:
                    rationale = f"Haversine distance {distance_km} km at {speed_kmh} km/h avg."
                engine = "haversine"

            status, found = _compute_zone_status(zone, situation)
            if not found:
                rationale = f"{rationale} (access unknown)".strip()

            implied_speed = (
                round(distance_km / (eta_min / 60.0), 2)
                if distance_km is not None and eta_min
                else None
            )

            route: Dict[str, Any] = {
                "zone": zone,
                "from": {"lat": origin[0], "lon": origin[1]},
                "to": {"lat": coords[0], "lon": coords[1]},
                "distance_km": distance_km,
                "eta_minutes": eta_min,
                "status": status,
                "rationale": rationale,
                "routing_engine": engine,
            }
            if implied_speed is not None:
                route["implied_speed_kmh"] = implied_speed
        else:
            route = {
                "zone": zone,
                "from": {"lat": origin[0], "lon": origin[1]},
                "to": None,
                "distance_km": None,
                "eta_minutes": None,
                "status": "unlocated",
                "rationale": "Zone could not be geocoded",
                "routing_engine": "none",
            }
        routes.append(route)

    narrative = "Routes computed in code."
    if situation and situation.get("blocked_routes"):
        narrative += " Blocked or limited roads named in the scenario are NOT modelled in these ETAs."

    return {
        "narrative": narrative,
        "route_order": [r["zone"] for r in routes],
        "routes": routes,
    }


def _merge_llm_routes(base: Dict[str, Any], llm: Dict[str, Any]) -> Dict[str, Any]:
    llm_by_zone = {r["zone"]: r for r in llm.get("routes", []) if isinstance(r, dict) and r.get("zone")}
    for route in base.get("routes", []):
        zone = route.get("zone")
        if zone in llm_by_zone:
            patch = llm_by_zone[zone]
            if patch.get("rationale"):
                route["llm_note"] = str(patch["rationale"])

    computed_order = base.get("route_order", [])
    llm_order = llm.get("route_order")
    if (
        isinstance(llm_order, list)
        and len(llm_order) == len(computed_order)
        and set(llm_order) == set(computed_order)
    ):
        base["route_order"] = llm_order

    return base


def plan_routes(
    task_assignments: List[Dict[str, Any]],
    context: Optional[SwarmContext] = None,
    allocations: Optional[Dict[str, Any]] = None,
    origin: Optional[Tuple[float, float]] = None,
) -> Dict[str, Any]:
    print("[Routing] Planning routes with situation awareness")
    try:
        scenario_text = context.scenario_text if context else ""
        situation = context.situation if context else None
        if origin is None and scenario_text:
            origin = origin_for_scenario(scenario_text)

        base = _heuristic_routes(task_assignments, origin, scenario_text, situation)

        def fallback():
            return base

        payload = {"task_assignments": task_assignments, "base_routes": base}
        if allocations:
            payload["allocations"] = allocations
        user = json.dumps(payload, indent=2)
        if context:
            user = context.prompt_block(user)

        llm_out = agent_json_step(AGENT_NAME, ROUTING_SYSTEM, user, fallback)
        merged = _merge_llm_routes(base, llm_out)

        output = {
            "agent": AGENT_NAME,
            "system_message": SYSTEM_MESSAGE,
            "narrative": merged.get("narrative", ""),
            "route_order": merged.get("route_order", []),
            "routes": merged.get("routes", []),
            "routing_engine": merged.get("routing_engine", "haversine"),
            "llm_used": llm_out.get("llm_used", False),
            "model_used": llm_out.get("model_used", "offline"),
            "latency_ms": llm_out.get("latency_ms", 0),
        }
        if llm_out.get("llm_error"):
            output["llm_error"] = llm_out["llm_error"]
        print("[Routing] Output:", json.dumps(output, indent=2))
        return output
    except Exception as e:
        print(f"[Routing] Error: {e}\n{traceback.format_exc()}")
        return {"agent": AGENT_NAME, "error": str(e)}
