"""Deterministic SHA-256 response cache for Gemini calls."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from backend.config import GeminiRole
from backend.db import mutate_store, read_store

CACHE_SCHEMA_VERSION = "v1"
MAX_CACHE_ENTRIES = 120


def build_cache_key(role: GeminiRole, model: str, payload: Any) -> str:
    canonical = json.dumps(
        {
            "version": CACHE_SCHEMA_VERSION,
            "role": role,
            "model": model,
            "payload": payload,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def get_cached(key: str) -> dict[str, Any] | None:
    store = read_store()
    entry = store.get("cache", {}).get(key)
    return entry.get("value") if isinstance(entry, dict) else None


def set_cached(key: str, role: GeminiRole, value: dict[str, Any]) -> None:
    def _update(store: dict[str, Any]) -> None:
        cache = store.setdefault("cache", {})
        cache[key] = {
            "role": role,
            "savedAt": datetime.now(timezone.utc).isoformat(),
            "value": value,
        }
        if len(cache) > MAX_CACHE_ENTRIES:
            oldest = sorted(cache.items(), key=lambda kv: kv[1].get("savedAt", ""))
            for k, _ in oldest[: len(cache) - MAX_CACHE_ENTRIES]:
                cache.pop(k, None)

    mutate_store(_update)


def clear_cache() -> int:
    def _clear(store: dict[str, Any]) -> int:
        count = len(store.get("cache", {}))
        store["cache"] = {}
        return count

    return int(mutate_store(_clear))
