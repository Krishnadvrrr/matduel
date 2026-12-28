"""Centralized token & request quota management across all 4 Gemini roles."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from backend.config import GeminiRole
from backend.db import mutate_store, read_store


class BudgetExceededError(RuntimeError):
    """Raised when a daily global or per-module Gemini quota is reached."""


def check_budget(role: GeminiRole) -> None:
    store = read_store()
    budget = store["budget"]
    usage_by_role = store["usageByRole"]

    total_reqs = sum(v["requests"] for v in usage_by_role.values())
    total_toks = sum(v["totalTokens"] for v in usage_by_role.values())

    if total_reqs >= budget["dailyRequestBudget"]:
        raise BudgetExceededError(
            f"Daily Gemini request budget reached ({budget['dailyRequestBudget']})."
        )
    if total_toks >= budget["dailyTokenBudget"]:
        raise BudgetExceededError(
            f"Daily Gemini token budget reached ({budget['dailyTokenBudget']})."
        )

    if budget.get("equalModuleAllocation"):
        role_stats = usage_by_role[role]
        role_req_cap = max(1, budget["dailyRequestBudget"] // 4)
        role_tok_cap = max(250, budget["dailyTokenBudget"] // 4)
        if role_stats["requests"] >= role_req_cap:
            raise BudgetExceededError(
                f"Equal-share request limit reached for module '{role}' ({role_req_cap})."
            )
        if role_stats["totalTokens"] >= role_tok_cap:
            raise BudgetExceededError(
                f"Equal-share token limit reached for module '{role}' ({role_tok_cap})."
            )


def record_success(
    role: GeminiRole,
    input_tokens: int,
    output_tokens: int,
    thought_tokens: int,
    total_tokens: int,
) -> None:
    def _update(store: dict[str, Any]) -> None:
        stats = store["usageByRole"][role]
        stats["requests"] += 1
        stats["inputTokens"] += max(0, int(input_tokens))
        stats["outputTokens"] += max(0, int(output_tokens))
        stats["thoughtTokens"] += max(0, int(thought_tokens))
        stats["totalTokens"] += max(0, int(total_tokens))
        store["lastSuccessAt"] = datetime.now(timezone.utc).isoformat()

    mutate_store(_update)


def record_cache_hit(role: GeminiRole) -> None:
    def _update(store: dict[str, Any]) -> None:
        store["usageByRole"][role]["cacheHits"] += 1

    mutate_store(_update)


def record_error(role: GeminiRole, message: str) -> None:
    def _update(store: dict[str, Any]) -> None:
        store["usageByRole"][role]["errors"] += 1
        store["lastError"] = {
            "role": role,
            "message": message[:300],
            "at": datetime.now(timezone.utc).isoformat(),
        }

    mutate_store(_update)


def get_usage_snapshot() -> dict[str, Any]:
    store = read_store()
    by_role = store["usageByRole"]
    budget = store["budget"]
    totals = {
        "requests": sum(v["requests"] for v in by_role.values()),
        "errors": sum(v["errors"] for v in by_role.values()),
        "cacheHits": sum(v["cacheHits"] for v in by_role.values()),
        "inputTokens": sum(v["inputTokens"] for v in by_role.values()),
        "outputTokens": sum(v["outputTokens"] for v in by_role.values()),
        "thoughtTokens": sum(v["thoughtTokens"] for v in by_role.values()),
        "totalTokens": sum(v["totalTokens"] for v in by_role.values()),
    }
    return {
        "usageDate": store["usageDate"],
        "budget": budget,
        "totals": totals,
        "remaining": {
            "requests": max(0, budget["dailyRequestBudget"] - totals["requests"]),
            "tokens": max(0, budget["dailyTokenBudget"] - totals["totalTokens"]),
        },
        "usageByRole": by_role,
        "cacheEntries": len(store.get("cache", {})),
        "lastSuccessAt": store.get("lastSuccessAt"),
        "lastError": store.get("lastError"),
    }


def update_budget_settings(
    daily_token_budget: int,
    daily_request_budget: int,
    max_output_tokens: int,
    equal_module_allocation: bool,
) -> dict[str, Any]:
    def _update(store: dict[str, Any]) -> dict[str, Any]:
        store["budget"] = {
            "dailyTokenBudget": daily_token_budget,
            "dailyRequestBudget": daily_request_budget,
            "maxOutputTokens": max_output_tokens,
            "equalModuleAllocation": equal_module_allocation,
        }
        return store["budget"]

    return mutate_store(_update)
