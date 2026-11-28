"""Configuration from the environment. Nothing secret is hardcoded here.

The app is fully functional with no configuration: if the LLM settings are
missing, `llm_enabled()` is False and the interpreter uses its keyword
fallback. That is a supported mode, not an error.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()

LLM_API_KEY: str = os.getenv("LLM_API_KEY", "").strip()
LLM_MODEL: str = os.getenv("LLM_MODEL", "").strip()
LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "").strip().rstrip("/")

try:
    LLM_TIMEOUT: float = float(os.getenv("LLM_TIMEOUT", "12"))
except ValueError:
    LLM_TIMEOUT = 12.0


def llm_enabled() -> bool:
    """True only when all three provider settings are present."""
    return bool(LLM_API_KEY and LLM_MODEL and LLM_BASE_URL)


def describe() -> str:
    """One-line boot summary. Never prints the key itself."""
    if llm_enabled():
        return f"LLM enabled — {LLM_MODEL} @ {LLM_BASE_URL} (timeout {LLM_TIMEOUT:g}s)"
    return "LLM disabled — keyword fallback only"
