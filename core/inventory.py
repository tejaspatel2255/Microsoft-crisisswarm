"""Resource inventory dataclass for CrisisSwarm."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class Inventory:
    """Available emergency resources. None means unknown."""

    ambulances: Optional[int] = None
    medical_teams: Optional[int] = None
    shelters: Optional[int] = None
