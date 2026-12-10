"""LLM configuration from environment variables / a local .env file. The API key is never printed or serialised."""
from __future__ import annotations
import os
from dataclasses import dataclass, field
from typing import Optional


def _float(name: str) -> Optional[float]:
    v = os.environ.get(name, "").strip()
    try:
        return float(v) if v else None
    except ValueError:
        return None


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


@dataclass(frozen=True)
class LLMConfig:
    provider: str = "none"                  # none | anthropic | openai_compat
    model: str = "claude-haiku-5-5"
    api_key: str = field(default="", repr=False)   # repr=False: never shown in logs/tracebacks
    base_url: str = ""
    timeout_seconds: float = 30.0
    max_output_tokens: int = 1500
    max_calls_per_investigation: int = 3
    max_retries: int = 2
    backoff_base_seconds: float = 1.0
    price_input_per_mtok: Optional[float] = None
    price_output_per_mtok: Optional[float] = None

    @classmethod
    def from_env(cls, load_dotenv_file: bool = True) -> "LLMConfig":
        if load_dotenv_file:
            try:
                from dotenv import load_dotenv
                from drifttrace.utils.paths import ROOT
                load_dotenv(ROOT / ".env", override=False)
            except Exception:
                pass
        return cls(provider=os.environ.get("LLM_PROVIDER", "none").strip().lower() or "none",
                   model=os.environ.get("LLM_MODEL", "claude-haiku-5-5").strip(), api_key=os.environ.get("LLM_API_KEY", "").strip(),
                   base_url=os.environ.get("LLM_BASE_URL", "").strip(), timeout_seconds=_float("LLM_TIMEOUT_SECONDS") or 30.0,
                   max_output_tokens=_int("LLM_MAX_OUTPUT_TOKENS", 1500), max_calls_per_investigation=_int("LLM_MAX_CALLS_PER_INVESTIGATION", 3),
                   max_retries=_int("LLM_MAX_RETRIES", 2), price_input_per_mtok=_float("LLM_PRICE_INPUT_PER_MTOK"),
                   price_output_per_mtok=_float("LLM_PRICE_OUTPUT_PER_MTOK"))

    def public(self) -> dict:
        """Safe-to-expose view: no key, only whether one is set."""
        return {"provider": self.provider, "model": self.model, "api_key_configured": bool(self.api_key), "base_url": self.base_url or None,
                "timeout_seconds": self.timeout_seconds, "max_output_tokens": self.max_output_tokens,
                "max_calls_per_investigation": self.max_calls_per_investigation, "pricing_configured": self.price_input_per_mtok is not None and self.price_output_per_mtok is not None}

    def is_live(self) -> bool:
        if self.provider == "anthropic":
            return bool(self.api_key)
        if self.provider == "openai_compat":
            return bool(self.base_url) and (bool(self.api_key) or "localhost" in self.base_url or "127.0.0.1" in self.base_url)
        return False
