import re


class ScenarioParseError(ValueError):
    """Raised when no zones with casualty counts can be parsed from scenario text."""


# Known limitation: zone names that contain digits (for example 'Zone 4') are not matched.
ZONE_RE = re.compile(r"([^\W\d_][^\n\d():;,.]*?)\s*\((\d{1,6})\)")


def parse_zones(text: str) -> dict[str, int]:
    """Extract zone names and casualty counts from text, summing duplicates."""
    zones: dict[str, int] = {}
    for match in ZONE_RE.finditer(text or ""):
        name = match.group(1).strip()
        count = int(match.group(2))
        if name:
            zones[name] = zones.get(name, 0) + count
    if not zones:
        raise ScenarioParseError("No zones with casualty counts found")
    return zones
