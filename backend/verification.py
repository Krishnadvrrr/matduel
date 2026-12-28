"""Human engineering verification queue persistence."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from backend.db import mutate_store, read_store


def create_verification_record(
    *,
    module: str,
    title: str,
    summary: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    record = {
        "id": f"VER-{uuid.uuid4().hex[:8].upper()}",
        "module": module,
        "title": title,
        "summary": summary[:320],
        "status": "pending_review",
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "decidedAt": None,
        "reviewerName": None,
        "reviewerNote": None,
        "payload": payload,
    }

    def _insert(store: dict[str, Any]) -> None:
        items = store.setdefault("verifications", [])
        items.insert(0, record)
        del items[100:]

    mutate_store(_insert)
    return record


def list_verifications() -> list[dict[str, Any]]:
    return list(read_store().get("verifications", []))


def decide_verification(
    verification_id: str,
    *,
    decision: str,
    reviewer_name: str,
    reviewer_note: str,
) -> dict[str, Any] | None:
    def _update(store: dict[str, Any]) -> dict[str, Any] | None:
        for item in store.get("verifications", []):
            if item.get("id") == verification_id:
                item["status"] = decision
                item["reviewerName"] = reviewer_name
                item["reviewerNote"] = reviewer_note
                item["decidedAt"] = datetime.now(timezone.utc).isoformat()
                return item
        return None

    return mutate_store(_update)
