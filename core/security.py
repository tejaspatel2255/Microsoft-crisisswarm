"""Security helpers: password check, scenario sanitization, PII redaction, and rate limiting."""
from __future__ import annotations

import hmac
import os
import re
import time
from collections import deque
from typing import Deque, Dict, Tuple


def check_password(entered: str) -> bool:
    """Constant-time password check against env APP_PASSWORD."""
    expected = os.environ.get("APP_PASSWORD")
    if not expected:
        if os.environ.get("CRISISSWARM_ENV", "").lower() == "production":
            raise RuntimeError("APP_PASSWORD must be set when CRISISSWARM_ENV=production.")
        return True
    return hmac.compare_digest(entered or "", expected)


_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WHITESPACE_RE = re.compile(r"\s{2,}")


def sanitize_scenario(text: str, max_len: int = 4000) -> Tuple[str, bool]:
    """Strip control chars, collapse long whitespace runs, and truncate to max_len."""
    cleaned = _CONTROL_RE.sub("", text or "")
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    if len(cleaned) > max_len:
        return cleaned[:max_len], True
    return cleaned, False


_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s\-().]{7,}\d)")
_NATIONAL_ID_RE = re.compile(r"\b\d{12}\b")


def redact_pii(text: str) -> str:
    """Replace emails, phone numbers, and 12-digit national IDs with [REDACTED]."""
    if os.environ.get("REDACT_PII", "true").lower() not in ("1", "true", "yes"):
        return text
    out = _EMAIL_RE.sub("[REDACTED]", text)
    out = _NATIONAL_ID_RE.sub("[REDACTED]", out)
    out = _PHONE_RE.sub("[REDACTED]", out)
    return out


class RateLimiter:
    """In-memory rate limiter for per-session hourly and global daily limits."""

    def __init__(self, max_per_hour: int = 10, max_per_day: int = 100) -> None:
        self.max_per_hour = max_per_hour
        self.max_per_day = max_per_day
        self._session_runs: Dict[str, Deque[float]] = {}
        self._global_runs: Deque[float] = deque()

    def allow(self, session_id: str) -> Tuple[bool, str]:
        now = time.monotonic()
        hour_ago = now - 3600.0
        day_ago = now - 86400.0

        while self._global_runs and self._global_runs[0] < day_ago:
            self._global_runs.popleft()
        if len(self._global_runs) >= self.max_per_day:
            return False, f"Global daily limit ({self.max_per_day}) reached."

        q = self._session_runs.setdefault(session_id, deque())
        while q and q[0] < hour_ago:
            q.popleft()
        if len(q) >= self.max_per_hour:
            return False, f"Hourly session limit ({self.max_per_hour}) reached."

        q.append(now)
        self._global_runs.append(now)
        return True, ""
