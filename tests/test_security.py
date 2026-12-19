import pytest
from core.security import RateLimiter, check_password, redact_pii, sanitize_scenario


def test_password_compare(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_PASSWORD", "secret123")
    assert check_password("secret123") is True
    assert check_password("wrong") is False


def test_sanitize_scenario_truncation() -> None:
    long_text = "A" * 5000
    clean, truncated = sanitize_scenario(long_text, max_len=4000)
    assert len(clean) == 4000
    assert truncated is True


def test_redact_pii(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDACT_PII", "true")
    assert "[REDACTED]" in redact_pii("Contact john.doe@example.com")
    assert "[REDACTED]" in redact_pii("Call +1 (555) 234-5678")
    assert "[REDACTED]" in redact_pii("ID 123456789012")


def test_rate_limiter_blocks_11th_run() -> None:
    rl = RateLimiter(max_per_hour=10, max_per_day=100)
    for _ in range(10):
        ok, _ = rl.allow("sess-1")
        assert ok is True
    ok11, msg = rl.allow("sess-1")
    assert ok11 is False
    assert "limit" in msg.lower()
