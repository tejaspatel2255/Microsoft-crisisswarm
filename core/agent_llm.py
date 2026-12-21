"""Helpers for Groq-powered agent steps with safe fallbacks."""
from __future__ import annotations

import logging
import time

logger = logging.getLogger(__name__)
from typing import Any, Callable, Dict, Optional
from pydantic import BaseModel, ValidationError

from core import groq_client
from core.groq_client import LLMRunState


def agent_json_step(
    agent_name: str,
    system_prompt: str,
    user_prompt: str,
    fallback: Callable[[], Dict[str, Any]],
    schema: Optional[type[BaseModel]] = None,
    llm_state: Optional[LLMRunState] = None,
) -> Dict[str, Any]:
    """Run a Groq JSON step; on failure return fallback() plus error metadata."""
    state = llm_state or LLMRunState()
    model_name = groq_client.resolve_model() if groq_client.is_configured() else "offline"
    started = time.perf_counter()

    if not groq_client.is_configured():
        out = fallback()
        out["llm_used"] = False
        out["model_used"] = "offline"
        out["latency_ms"] = int((time.perf_counter() - started) * 1000)
        out["agent"] = agent_name
        return out

    if state.is_disabled():
        out = fallback()
        out["llm_used"] = False
        out["degraded"] = True
        out["llm_error"] = state.reason or groq_client.quota_exhausted_message()
        out["model_used"] = "offline"
        out["latency_ms"] = int((time.perf_counter() - started) * 1000)
        out["agent"] = agent_name
        return out

    try:
        data = groq_client.chat_json(system_prompt, user_prompt, llm_state=state)
        if not isinstance(data, dict):
            raise TypeError("LLM returned non-object JSON")
        if schema is not None:
            try:
                data = schema.model_validate(data).model_dump()
            except ValidationError as verr:
                summary = str(verr)[:400]
                retry_prompt = (
                    f"{user_prompt}\n\n"
                    f"Your last JSON was invalid: {summary}. Return corrected JSON only."
                )
                data = groq_client.chat_json(system_prompt, retry_prompt, llm_state=state)
                try:
                    data = schema.model_validate(data).model_dump()
                except ValidationError as verr2:
                    out = fallback()
                    out["llm_used"] = False
                    out["degraded"] = True
                    out["llm_error"] = f"schema validation failed: {str(verr2)[:400]}"
                    out["model_used"] = "offline"
                    out["latency_ms"] = int((time.perf_counter() - started) * 1000)
                    out["agent"] = agent_name
                    return out
        data["llm_used"] = True
        data["model_used"] = state.last_model_used or f"groq:{model_name}"
        if state.last_key_used is not None:
            data["key_used"] = state.last_key_used
        data["latency_ms"] = int((time.perf_counter() - started) * 1000)
        data["agent"] = agent_name
        return data
    except Exception as exc:
        out = fallback()
        out["llm_used"] = False
        out["degraded"] = True
        out["llm_error"] = str(exc)
        out["model_used"] = "offline"
        out["latency_ms"] = int((time.perf_counter() - started) * 1000)
        out["agent"] = agent_name
        logger.warning("%s Groq step failed: %s", agent_name, exc)
        return out


def step_metadata(blob: Dict[str, Any], agent: str) -> Dict[str, Any]:
    """Normalize per-agent metadata for the dashboard."""
    meta: Dict[str, Any] = {
        "agent": agent,
        "llm_used": bool(blob.get("llm_used")),
        "model_used": blob.get("model_used") or ("groq" if blob.get("llm_used") else "offline"),
        "latency_ms": blob.get("latency_ms", 0),
        "mode": "groq" if blob.get("llm_used") else "offline",
        "llm_error": blob.get("llm_error"),
        "degraded": bool(blob.get("degraded")),
        "error": blob.get("error"),
    }
    if blob.get("key_used") is not None:
        meta["key_used"] = blob["key_used"]
    return meta
