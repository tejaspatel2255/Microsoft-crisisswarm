"""Delivery channel abstraction for CrisisSwarm communications."""
from __future__ import annotations

from typing import Dict, Optional, Protocol


class DeliveryChannel(Protocol):
    """Protocol for outbound alert delivery channels."""

    def send(
        self,
        recipient_type: str,
        message: str,
        contact: Optional[str] = None,
    ) -> Dict[str, str]:
        """Attempt to deliver a message and return {'status': ..., 'detail': ...}."""
        ...


class LogOnlyChannel:
    """No-op delivery channel that marks messages as not delivered."""

    def send(
        self,
        recipient_type: str,
        message: str,
        contact: Optional[str] = None,
    ) -> Dict[str, str]:
        return {
            "status": "not_delivered",
            "detail": "No delivery channel configured",
        }


def get_channel() -> DeliveryChannel:
    # TODO: A real SMS / email / CAP channel goes here later.
    return LogOnlyChannel()
