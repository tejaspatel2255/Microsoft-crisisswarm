from types import SimpleNamespace
from typing import Any, Dict, List
import httpx
import pytest
from openai import AuthenticationError, RateLimitError

import core.groq_client as gc
from core.context import SwarmContext


def _resp(content: str, finish_reason: str = "stop") -> Any:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content), finish_reason=finish_reason)],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
    )


def _rate_limit_err() -> RateLimitError:
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp = httpx.Response(429, request=req, headers={"retry-after": "0"})
    return RateLimitError("rate limit", response=resp, body=None)


def _auth_err() -> AuthenticationError:
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp = httpx.Response(401, request=req)
    return AuthenticationError("bad key", response=resp, body=None)


def test_429_then_success(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gc.time, "sleep", lambda _: None)
    calls: List[int] = []

    def create(**kwargs: Any) -> Any:
        calls.append(1)
        if len(calls) == 1:
            raise _rate_limit_err()
        return _resp("ok")

    rot = gc.GroqKeyRotator(keys=["k1"])
    monkeypatch.setattr(rot, "_build_client", lambda k: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    out = rot.chat_complete("m", [{"role": "user", "content": "hi"}])
    assert out == "ok"
    assert len(calls) == 2


def test_timeout_then_success(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gc.time, "sleep", lambda _: None)
    calls: List[int] = []

    def create(**kwargs: Any) -> Any:
        calls.append(1)
        if len(calls) == 1:
            raise TimeoutError("timed out")
        return _resp("ok")

    rot = gc.GroqKeyRotator(keys=["k1"])
    monkeypatch.setattr(rot, "_build_client", lambda k: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    out = rot.chat_complete("m", [{"role": "user", "content": "hi"}])
    assert out == "ok"


def test_finish_reason_length_retries_with_4096(monkeypatch: pytest.MonkeyPatch) -> None:
    seen_max_tokens: List[int] = []

    def create(**kwargs: Any) -> Any:
        seen_max_tokens.append(kwargs["max_tokens"])
        if len(seen_max_tokens) == 1:
            return _resp('{"partial": ', finish_reason="length")
        return _resp('{"ok": true}', finish_reason="stop")

    rot = gc.GroqKeyRotator(keys=["k1"])
    monkeypatch.setattr(rot, "_build_client", lambda k: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    monkeypatch.setattr(gc, "_get_rotator", lambda: rot)
    out = gc.chat_json("sys", "usr")
    assert out == {"ok": True}
    assert seen_max_tokens == [2048, 4096]


def test_401_rotates_to_key_2(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gc.time, "sleep", lambda _: None)
    used_keys: List[str] = []

    def build(key: str) -> Any:
        def create(**kwargs: Any) -> Any:
            used_keys.append(key)
            if key == "k1":
                raise _auth_err()
            return _resp("ok-from-k2")
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    rot = gc.GroqKeyRotator(keys=["k1", "k2"])
    monkeypatch.setattr(rot, "_build_client", build)
    out = rot.chat_complete("m", [{"role": "user", "content": "hi"}])
    assert out == "ok-from-k2"
    assert used_keys == ["k1", "k2"]


def test_total_deadline_exceeded_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    times = iter([0.0, 50.0])
    monkeypatch.setattr(gc.time, "monotonic", lambda: next(times))
    rot = gc.GroqKeyRotator(keys=["k1"])
    with pytest.raises(TimeoutError):
        rot.chat_complete("m", [{"role": "user", "content": "hi"}])


def test_two_contexts_do_not_share_disabled_state() -> None:
    ctx1 = SwarmContext(scenario_text="s1")
    ctx2 = SwarmContext(scenario_text="s2")
    ctx1.llm_state.mark_disabled("quota")
    assert ctx1.llm_state.is_disabled() is True
    assert ctx2.llm_state.is_disabled() is False


def test_fallback_provider_used_when_groq_429(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gc.time, "sleep", lambda _: None)

    def create(**kwargs: Any) -> Any:
        raise _rate_limit_err()

    rot = gc.GroqKeyRotator(keys=["k1"])
    monkeypatch.setattr(rot, "_build_client", lambda k: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    monkeypatch.setattr(gc, "_get_rotator", lambda: rot)

    class FakeFB:
        name = "openrouter"
        model = "gpt-4o-mini"

        def chat(self, messages: List[Dict[str, str]], **kwargs: Any) -> str:
            return '{"ok": true}'

    monkeypatch.setattr(gc, "get_fallback_provider", lambda: FakeFB())
    state = gc.LLMRunState()
    out = gc.chat_json("sys", "usr", llm_state=state)
    assert out == {"ok": True}
    assert state.last_model_used is not None
    assert state.last_model_used.startswith("openrouter:")
