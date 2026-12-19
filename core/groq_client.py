"""Groq API client with key rotation, timeouts, truncation detection, and fallback."""
from __future__ import annotations

import json
import logging
import os
import random
import re
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import httpx
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    OpenAI,
    RateLimitError,
)

from config import settings
from core.llm_provider import get_fallback_provider

logger = logging.getLogger(__name__)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "llama-3.3-70b-versatile"
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class LLMTruncatedError(RuntimeError):
    """Raised when the LLM stops due to max_tokens (finish_reason == 'length')."""


@dataclass
class LLMRunState:
    """Per-run LLM state stored on SwarmContext (never shared globally)."""

    disabled: bool = False
    reason: Optional[str] = None
    last_key_used: Optional[int] = None
    last_model_used: Optional[str] = None

    def mark_disabled(self, reason: str) -> None:
        self.disabled = True
        self.reason = reason

    def is_disabled(self) -> bool:
        return self.disabled


def _is_valid_key(key: Optional[str]) -> bool:
    if not key:
        return False
    stripped = key.strip()
    return bool(stripped and stripped not in ("<placeholder>", "your_groq_api_key_here"))


def _load_keys_from_env() -> List[str]:
    keys: List[str] = []
    for env_name in ("GROQ_API_KEY", "GROQ_API_KEY_2"):
        val = os.environ.get(env_name)
        if _is_valid_key(val) and val.strip() not in keys:  # type: ignore[union-attr]
            keys.append(val.strip())  # type: ignore[union-attr]
    return keys


def is_rotatable_error(exc: BaseException) -> bool:
    """Return True only for RateLimitError, AuthenticationError, or status 401/429."""
    if isinstance(exc, (RateLimitError, AuthenticationError)):
        return True
    status = getattr(exc, "status_code", None)
    return status in (401, 429)


def _is_retryable_error(exc: BaseException) -> bool:
    if isinstance(exc, (RateLimitError, APITimeoutError, APIConnectionError, TimeoutError, ConnectionError)):
        return True
    status = getattr(exc, "status_code", None)
    return status in RETRYABLE_STATUS_CODES or is_rotatable_error(exc)


def _retry_after_seconds(exc: BaseException) -> float:
    resp = getattr(exc, "response", None)
    headers = getattr(resp, "headers", None) if resp is not None else None
    if headers:
        ra = headers.get("retry-after") or headers.get("Retry-After")
        if ra is not None:
            try:
                return min(10.0, max(0.0, float(ra)))
            except (TypeError, ValueError):
                pass
    return 0.0


def quota_exhausted_message(exc: Optional[BaseException] = None) -> str:
    base = (
        "Groq API quota or rate limit reached. "
        "Note: a second key on the SAME Groq account does not add capacity; "
        "use a key from a separate Groq account or configure LLM_FALLBACK_*."
    )
    if exc is not None:
        return f"{base} ({exc})"
    return base


class GroqKeyRotator:
    """Manages Groq API keys with bounded retries and deadline."""

    def __init__(self, keys: Optional[List[str]] = None) -> None:
        self.keys: List[str] = keys if keys is not None else _load_keys_from_env()
        self.current_index: int = 0

    def _build_client(self, api_key: str) -> OpenAI:
        return OpenAI(
            api_key=api_key,
            base_url=GROQ_BASE_URL,
            timeout=25.0,
            max_retries=0,
        )

    def chat_complete(
        self,
        model: str,
        messages: List[Dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.2,
        json_mode: bool = False,
        llm_state: Optional[LLMRunState] = None,
    ) -> str:
        if not self.keys:
            raise RuntimeError("No Groq API keys configured.")

        deadline = time.monotonic() + 45.0
        last_exc: Optional[BaseException] = None
        max_attempts = 3

        for attempt in range(max_attempts):
            if time.monotonic() >= deadline:
                raise TimeoutError("Groq total deadline of 45s exceeded.")

            key_idx = self.current_index % len(self.keys)
            api_key = self.keys[key_idx]
            client = self._build_client(api_key)

            kwargs: Dict[str, Any] = {
                "model": model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
            }
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}

            try:
                resp = client.chat.completions.create(**kwargs)
                usage = getattr(resp, "usage", None)
                if usage is not None:
                    logger.debug(
                        "Groq usage model=%s prompt_tokens=%s completion_tokens=%s total_tokens=%s",
                        model,
                        getattr(usage, "prompt_tokens", None),
                        getattr(usage, "completion_tokens", None),
                        getattr(usage, "total_tokens", None),
                    )
                choice = resp.choices[0]
                if getattr(choice, "finish_reason", None) == "length":
                    raise LLMTruncatedError("Groq response truncated (finish_reason='length').")

                if llm_state is not None:
                    llm_state.last_key_used = key_idx + 1
                    llm_state.last_model_used = f"groq:{model}"
                self.current_index = key_idx
                return (choice.message.content or "").strip()

            except LLMTruncatedError:
                raise
            except Exception as exc:
                last_exc = exc
                if is_rotatable_error(exc) and len(self.keys) > 1:
                    self.current_index = (key_idx + 1) % len(self.keys)

                if attempt == max_attempts - 1 or not _is_retryable_error(exc):
                    if isinstance(exc, RateLimitError) and llm_state is not None:
                        llm_state.mark_disabled(quota_exhausted_message(exc))
                    raise

                backoff = min(2 ** attempt + random.random(), 8.0)
                ra = _retry_after_seconds(exc)
                wait_s = min(10.0, max(backoff, ra))
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Groq total deadline of 45s exceeded.") from exc
                time.sleep(min(wait_s, remaining))

        if last_exc is not None:
            raise last_exc
        raise RuntimeError("Groq chat_complete failed without exception.")


_rotator: Optional[GroqKeyRotator] = None


def _get_rotator() -> GroqKeyRotator:
    global _rotator
    if _rotator is None:
        _rotator = GroqKeyRotator()
    return _rotator


def reload_rotator() -> None:
    global _rotator
    _rotator = GroqKeyRotator()


def resolve_model(model: Optional[str] = None) -> str:
    return model or os.environ.get("GROQ_MODEL") or getattr(settings, "GROQ_MODEL", None) or DEFAULT_MODEL


def is_configured() -> bool:
    return len(_load_keys_from_env()) > 0


def get_active_key_info() -> Dict[str, int]:
    rot = _get_rotator()
    return {"active_key": rot.current_index + 1, "total_keys": len(rot.keys)}


def verify_connection(use_cache: bool = False) -> tuple[bool, str]:
    if not is_configured():
        return False, "Groq API key not configured."
    try:
        text = chat_text("Reply with OK.", "ping", max_tokens=16)
        return True, f"Connected (model {resolve_model()}). Reply: {text!r}"
    except Exception as exc:
        return False, f"Connection failed: {exc}"


def _extract_json_object(text: str) -> Dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def chat_json(
    system_prompt: str,
    user_prompt: str,
    model: Optional[str] = None,
    max_tokens: int = 2048,
    temperature: float = 0.2,
    llm_state: Optional[LLMRunState] = None,
) -> Dict[str, Any]:
    state = llm_state or LLMRunState()
    resolved = resolve_model(model)
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    rot = _get_rotator()
    try:
        try:
            raw = rot.chat_complete(
                resolved,
                messages,
                max_tokens=max_tokens,
                temperature=temperature,
                json_mode=True,
                llm_state=state,
            )
        except LLMTruncatedError:
            raw = rot.chat_complete(
                resolved,
                messages,
                max_tokens=4096,
                temperature=temperature,
                json_mode=True,
                llm_state=state,
            )
        return _extract_json_object(raw)
    except Exception:
        fb = get_fallback_provider()
        if fb is None:
            raise
        raw = fb.chat(messages, json_mode=True, max_tokens=max_tokens, temperature=temperature)
        state.last_model_used = f"{fb.name}:{fb.model}"
        return _extract_json_object(raw)


def chat_text(
    system_prompt: str,
    user_prompt: str,
    model: Optional[str] = None,
    max_tokens: int = 2048,
    temperature: float = 0.2,
    llm_state: Optional[LLMRunState] = None,
) -> str:
    state = llm_state or LLMRunState()
    resolved = resolve_model(model)
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    rot = _get_rotator()
    try:
        return rot.chat_complete(
            resolved,
            messages,
            max_tokens=max_tokens,
            temperature=temperature,
            json_mode=False,
            llm_state=state,
        )
    except Exception:
        fb = get_fallback_provider()
        if fb is None:
            raise
        out = fb.chat(messages, json_mode=False, max_tokens=max_tokens, temperature=temperature)
        state.last_model_used = f"{fb.name}:{fb.model}"
        return out
