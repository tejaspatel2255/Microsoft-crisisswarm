"""Configuration loader for CrisisSwarm.

This file defines the settings used across the project and reads
secrets from environment variables or a `.env` file. DO NOT commit
real credentials to git — `.env` is added to `.gitignore`.

Every value is read from the environment so deployment services
like Azure App Service can provide credentials via secure settings.
"""
from dataclasses import dataclass
import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

try:
	# optional convenience for local development
	from dotenv import load_dotenv
	load_dotenv(override=False)
except Exception:
	pass


@dataclass
class Settings:
	"""Application settings read from environment variables.

	All credentials must be supplied by the environment in production.
	"""
	GROQ_API_KEY: Optional[str] = None
	GROQ_API_KEY_2: Optional[str] = None
	GROQ_MODEL: Optional[str] = "llama-3.3-70b-versatile"
	GROQ_MAX_TOKENS: Optional[int] = 1024
	AZURE_MAPS_KEY: Optional[str] = None  # also enables geocoding via Azure Maps Search Fuzzy API
	STREAMLIT_PORT: Optional[int] = 8501
	SERVICE_NAME: Optional[str] = "CrisisSwarm"
	STRICT_MODE: bool = True
	LLM_FALLBACK_BASE_URL: Optional[str] = None
	LLM_FALLBACK_API_KEY: Optional[str] = None
	LLM_FALLBACK_MODEL: Optional[str] = None
	DATA_DIR: str = "./data"
	STORE_SCENARIO_TEXT: bool = True


def load_settings() -> Settings:
	"""Load settings from environment variables.

	Returns:
		Settings: populated settings dataclass
	"""
	def getenv(name: str, default=None):
		val = os.environ.get(name, default)
		if val == "" or val == "<placeholder>":
			return default
		return val

	def _strip_key(val: Optional[str]) -> Optional[str]:
		if val is None:
			return None
		return val.strip() or None

	def _parse_int(name: str, default: int) -> int:
		raw = getenv(name)
		if raw is None:
			return default
		try:
			return int(raw)
		except (TypeError, ValueError):
			logger.warning("Invalid integer for %s=%r; falling back to %d", name, raw, default)
			return default

	s = Settings(
		GROQ_API_KEY=_strip_key(getenv("GROQ_API_KEY")),
		GROQ_API_KEY_2=_strip_key(getenv("GROQ_API_KEY_2")),
		GROQ_MODEL=getenv("GROQ_MODEL") or "llama-3.3-70b-versatile",
		GROQ_MAX_TOKENS=_parse_int("GROQ_MAX_TOKENS", 1024),
		AZURE_MAPS_KEY=getenv("AZURE_MAPS_KEY"),
		STREAMLIT_PORT=_parse_int("STREAMLIT_PORT", 8501),
		SERVICE_NAME=getenv("SERVICE_NAME", "CrisisSwarm"),
		STRICT_MODE=str(getenv("CRISISSWARM_STRICT", "true")).lower() in ("1", "true", "yes"),
		LLM_FALLBACK_BASE_URL=_strip_key(getenv("LLM_FALLBACK_BASE_URL")),
		LLM_FALLBACK_API_KEY=_strip_key(getenv("LLM_FALLBACK_API_KEY")),
		LLM_FALLBACK_MODEL=_strip_key(getenv("LLM_FALLBACK_MODEL")),
		DATA_DIR=getenv("DATA_DIR") or "./data",
		STORE_SCENARIO_TEXT=str(getenv("STORE_SCENARIO_TEXT", "true")).lower() in ("1", "true", "yes"),
	)

	# Basic sanity warning (does not reveal secrets)
	if not s.GROQ_API_KEY:
		print("WARNING: Groq API key not set. Set GROQ_API_KEY via environment variables or .env file.")

	return s


# module-level settings object for easy import
settings = load_settings()


def require_env_or_raise(name: str) -> str:
	"""Return an environment variable or raise an informative error.

	This helper is useful in places where the app cannot proceed without
	a particular credential.
	"""
	val = os.environ.get(name)
	if not val:
		raise EnvironmentError(f"Required environment variable '{name}' is not set.")
	return val


if __name__ == "__main__":
	# quick local check
	print("Loaded settings (redacted):")
	print("GROQ_API_KEY:", "set" if settings.GROQ_API_KEY else "NOT SET")
	print("GROQ_API_KEY_2:", "set" if settings.GROQ_API_KEY_2 else "NOT SET")
	print("AZURE_MAPS_KEY:", "set" if settings.AZURE_MAPS_KEY else "NOT SET")
