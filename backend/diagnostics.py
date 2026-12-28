"""Machine fault diagnosis module powered by Gemini Key 3 (supports optional images)."""

from __future__ import annotations

import base64
import json
from typing import Any

from backend.config import ALLOWED_IMAGE_MIME_TYPES, MAX_IMAGE_BYTES
from backend.gemini_client import call_gemini_json
from backend.schemas import FaultDiagnosisRequest
from backend.verification import create_verification_record

FAULT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "severityAssessment": {"type": "string"},
        "probableCauses": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "cause": {"type": "string"},
                    "likelihood": {"type": "string"},
                    "evidence": {"type": "string"},
                    "diagnosticCheck": {"type": "string"},
                },
                "required": ["cause", "likelihood", "evidence", "diagnosticCheck"],
            },
        },
        "immediateContainmentSteps": {"type": "array", "items": {"type": "string"}},
        "requiredMeasurements": {"type": "array", "items": {"type": "string"}},
        "lockoutTagoutNotes": {"type": "array", "items": {"type": "string"}},
        "missingInformation": {"type": "array", "items": {"type": "string"}},
        "disclaimer": {"type": "string"},
    },
    "required": [
        "severityAssessment",
        "probableCauses",
        "immediateContainmentSteps",
        "requiredMeasurements",
        "lockoutTagoutNotes",
        "missingInformation",
        "disclaimer",
    ],
}


def _validate_image(req: FaultDiagnosisRequest) -> tuple[str | None, str | None]:
    if req.image is None:
        return None, None
    if req.image.mime_type not in ALLOWED_IMAGE_MIME_TYPES:
        raise ValueError("Unsupported image type. Allowed: image/png, image/jpeg, image/webp.")
    raw = base64.b64decode(req.image.data_base64, validate=True)
    if len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("Image exceeds 6 MB upload limit.")
    return req.image.mime_type, req.image.data_base64


async def analyze_machine_fault(req: FaultDiagnosisRequest) -> dict[str, Any]:
    mime_type, img_b64 = _validate_image(req)
    system_instruction = (
        "You are MatDuel's Machine Fault Diagnosis Specialist (Key 3). "
        "Provide structured engineering diagnostic hypotheses with LOTO notes and measurement checks. "
        "Never claim certainty or replace licensed technician inspection."
    )
    payload = req.model_dump(exclude={"image"})
    if mime_type:
        payload["hasImage"] = True

    res = await call_gemini_json(
        role="diagnostics",
        system_instruction=system_instruction,
        prompt_text=f"Diagnose this machine fault report:\n{json.dumps(payload, indent=2)}",
        schema=FAULT_SCHEMA,
        cache_payload={"module": "faults", "input": payload, "imgLen": len(img_b64 or "")},
        image_mime_type=mime_type,
        image_base64=img_b64,
        bypass_cache=req.bypass_cache,
    )
    ver = create_verification_record(
        module="diagnostics",
        title=f"Fault: {req.machine_type}",
        summary=res["data"]["severityAssessment"],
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
