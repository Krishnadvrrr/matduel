"""Atomic JSON file persistence for usage tracking, cache entries, and human verification."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.config import GeminiRole, load_settings

_LOCK = threading.Lock()


def _today_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _empty_role_stats() -> dict[str, dict[str, int]]:
    roles: tuple[GeminiRole, ...] = ("proposer", "critic", "diagnostics", "safety_report")
    return {
        r: {
            "requests": 0,
            "errors": 0,
            "cacheHits": 0,
            "inputTokens": 0,
            "outputTokens": 0,
            "thoughtTokens": 0,
            "totalTokens": 0,
        }
        for r in roles
    }


def _default_store() -> dict[str, Any]:
    s = load_settings()
    return {
        "usageDate": _today_iso(),
        "budget": {
            "dailyTokenBudget": s.daily_token_budget,
            "dailyRequestBudget": s.daily_request_budget,
            "maxOutputTokens": s.max_output_tokens,
            "equalModuleAllocation": False,
        },
        "usageByRole": _empty_role_stats(),
        "lastSuccessAt": None,
        "lastError": None,
        "cache": {},
        "verifications": [],
    }


def _read_store_unlocked() -> dict[str, Any]:
    path = Path(load_settings().store_path)
    if not path.exists():
        return _default_store()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return _default_store()

    if data.get("usageDate") != _today_iso():
        data["usageDate"] = _today_iso()
        data["usageByRole"] = _empty_role_stats()
    return data


def _write_store_unlocked(data: dict[str, Any]) -> None:
    path = Path(load_settings().store_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def read_store() -> dict[str, Any]:
    with _LOCK:
        return _read_store_unlocked()


def mutate_store(fn: Any) -> Any:
    with _LOCK:
        data = _read_store_unlocked()
        result = fn(data)
        _write_store_unlocked(data)
        return result
