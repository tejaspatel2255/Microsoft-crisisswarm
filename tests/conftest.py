from typing import Any, Callable
import pytest

import core.groq_client


@pytest.fixture(autouse=True)
def _isolate_env_and_groq(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove API keys from os.environ and reload rotator so tests never hit the network."""
    for key in ("GROQ_API_KEY", "GROQ_API_KEY_2", "AZURE_MAPS_KEY"):
        monkeypatch.delenv(key, raising=False)
    core.groq_client.reload_rotator()


@pytest.fixture
def mock_llm(monkeypatch: pytest.MonkeyPatch) -> Callable[[Callable[..., Any]], None]:
    """Return a helper set_response(fn) that mocks core.groq_client."""
    def set_response(fn: Callable[..., Any]) -> None:
        monkeypatch.setattr(core.groq_client, "chat_json", fn)
        monkeypatch.setattr(core.groq_client, "is_configured", lambda: True)
        monkeypatch.setattr(core.groq_client, "is_temporarily_unavailable", lambda: (False, None), raising=False)

    return set_response
