"""Workplace safety screening module powered by Gemini Key 4 (supports optional images)."""

from __future__ import annotations

import base64
import json
from typing import Any

from backend.config import ALLOWED_IMAGE_MIME_TYPES, MAX_IMAGE_BYTES
from backend.gemini_client import call_gemini_json
from backend.schemas import SafetyAnalysisRequest
from backend.verification import create_verification_record

SAFETY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "overallRiskNote": {"type": "string"},
        "identifiedHazards": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "hazard": {"type": "string"},
                    "severity": {"type": "string"},
                    "exposure": {"type": "string"},
                    "controlHierarchy": {"type": "string"},
                },
                "required": ["hazard", "severity", "exposure", "controlHierarchy"],
            },
        },
        "immediateControls": {"type": "array", "items": {"type": "string"}},
        "ppeAndMonitoring": {"type": "array", "items": {"type": "string"}},
        "ehsReviewChecklist": {"type": "array", "items": {"type": "string"}},
        "missingInformation": {"type": "array", "items": {"type": "string"}},
        "disclaimer": {"type": "string"},
    },
    "required": [
        "overallRiskNote",
        "identifiedHazards",
        "immediateControls",
        "ppeAndMonitoring",
        "ehsReviewChecklist",
        "missingInformation",
        "disclaimer",
    ],
}


def _validate_image(req: SafetyAnalysisRequest) -> tuple[str | None, str | None]:
    if req.image is None:
        return None, None
    if req.image.mime_type not in ALLOWED_IMAGE_MIME_TYPES:
        raise ValueError("Unsupported image type. Allowed: image/png, image/jpeg, image/webp.")
    raw = base64.b64decode(req.image.data_base64, validate=True)
    if len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("Image exceeds 6 MB upload limit.")
    return req.image.mime_type, req.image.data_base64


async def analyze_workplace_safety(req: SafetyAnalysisRequest) -> dict[str, Any]:
    mime_type, img_b64 = _validate_image(req)
    system_instruction = (
        "You are MatDuel's Workplace Safety Analyst (Key 4). "
        "Identify hazards using the hierarchy of controls. Never certify any workplace or process as safe."
    )
    payload = req.model_dump(exclude={"image"})
    if mime_type:
        payload["hasImage"] = True

    res = await call_gemini_json(
        role="safety_report",
        system_instruction=system_instruction,
        prompt_text=f"Screen workplace hazards for this scenario:\n{json.dumps(payload, indent=2)}",
        schema=SAFETY_SCHEMA,
        cache_payload={"module": "safety", "input": payload, "imgLen": len(img_b64 or "")},
        image_mime_type=mime_type,
        image_base64=img_b64,
        bypass_cache=req.bypass_cache,
    )
    ver = create_verification_record(
        module="safety",
        title=f"Safety: {req.work_area}",
        summary=res["data"]["overallRiskNote"],
        payload={"request": payload, "analysis": res["data"]},
    )
    return {
        "verificationId": ver["id"],
        "model": res["model"],
        "keySource": res["keySource"],
        "cached": res["cached"],
        "totalTokens": res["totalTokens"],
        "analysis": res["data"],
    }
