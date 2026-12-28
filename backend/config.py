"""Environment-backed configuration and role-assigned Gemini key resolution."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal

GeminiRole = Literal["proposer", "critic", "diagnostics", "safety_report"]

ROLE_KEY_ENV: dict[GeminiRole, str] = {
    "proposer": "GEMINI_API_KEY_1",
    "critic": "GEMINI_API_KEY_2",
    "diagnostics": "GEMINI_API_KEY_3",
    "safety_report": "GEMINI_API_KEY_4",
}

ALLOWED_IMAGE_MIME_TYPES = frozenset(
    {"image/png", "image/jpeg", "image/webp"}
)
MAX_IMAGE_BYTES = 6 * 1024 * 1024


@dataclass(frozen=True)
class Settings:
    model: str
    max_output_tokens: int
    daily_token_budget: int
    daily_request_budget: int
    max_debate_rounds: int
    store_path: str
    allowed_origins: tuple[str, ...]


def load_settings() -> Settings:
    return Settings(
        model=os.getenv("GEMINI_MODEL", "gemini-helium"),
        max_output_tokens=max(128, int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "1024"))),
        daily_token_budget=max(1000, int(os.getenv("GEMINI_DAILY_TOKEN_BUDGET", "200000"))),
        daily_request_budget=max(10, int(os.getenv("GEMINI_DAILY_REQUEST_BUDGET", "250"))),
        max_debate_rounds=max(1, min(3, int(os.getenv("GEMINI_MAX_DEBATE_ROUNDS", "2")))),
        store_path=os.getenv("MATDUEL_STORE_PATH", ".data/matduel_backend_store.json"),
        allowed_origins=tuple(
            o.strip()
            for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",")
            if o.strip()
        ),
    )


def resolve_role_key(role: GeminiRole) -> tuple[str | None, str]:
    """Return (api_key, env_var_name). Never logs or returns key values to clients."""
    primary_env = ROLE_KEY_ENV[role]
    primary_val = (os.getenv(primary_env) or "").strip()
    if primary_val:
        return primary_val, primary_env

    fallback_val = (os.getenv("GEMINI_API_KEY") or "").strip()
    if fallback_val:
        return fallback_val, "GEMINI_API_KEY"

    return None, "missing"


def get_role_readiness() -> dict[GeminiRole, dict[str, object]]:
    out: dict[GeminiRole, dict[str, object]] = {}
    for role in ("proposer", "critic", "diagnostics", "safety_report"):
        key, source = resolve_role_key(role)  # type: ignore[arg-type]
        out[role] = {  # type: ignore[index]
            "configured": key is not None,
            "sourceEnv": source,
            "preferredEnv": ROLE_KEY_ENV[role],  # type: ignore[index]
        }
    return out
