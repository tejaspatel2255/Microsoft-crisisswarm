"""LLM provider abstraction and OpenAI-compatible fallback provider."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Protocol
import httpx
from openai import OpenAI

from config import settings


class LLMProvider(Protocol):
    """Protocol for chat completion providers."""

    name: str
    model: str

    def chat(
        self,
        messages: List[Dict[str, str]],
        *,
        json_mode: bool = False,
        max_tokens: int = 2048,
        temperature: float = 0.2,
    ) -> str:
        ...


class OpenAICompatProvider:
    """Fallback provider for any OpenAI-compatible endpoint (e.g. OpenRouter, Azure)."""

    def __init__(self, base_url: str, api_key: str, model: str, name: str = "fallback") -> None:
        self.name = name
        self.model = model
        self._client = OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=25.0,
            max_retries=0,
        )

    def chat(
        self,
        messages: List[Dict[str, str]],
        *,
        json_mode: bool = False,
        max_tokens: int = 2048,
        temperature: float = 0.2,
    ) -> str:
        kwargs: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        resp = self._client.chat.completions.create(**kwargs)
        return (resp.choices[0].message.content or "").strip()


def get_fallback_provider() -> Optional[OpenAICompatProvider]:
    """Return configured OpenAICompatProvider or None if not configured."""
    base_url = (getattr(settings, "LLM_FALLBACK_BASE_URL", None) or "").strip()
    api_key = (getattr(settings, "LLM_FALLBACK_API_KEY", None) or "").strip()
    model = (getattr(settings, "LLM_FALLBACK_MODEL", None) or "").strip()
    if base_url and api_key and model:
        return OpenAICompatProvider(base_url=base_url, api_key=api_key, model=model)
    return None
