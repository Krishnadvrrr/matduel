"""Evidence-based report synthesis using Gemini Key 4 (safety_report role)."""

from __future__ import annotations

import json
from typing import Any

from backend.gemini_client import call_gemini_json

SUMMARY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "executiveSummary": {"type": "string"},
        "calculatedEvidenceHighlights": {"type": "array", "items": {"type": "string"}},
        "aiInterpretation": {"type": "string"},
        "assumptionsAndLimits": {"type": "array", "items": {"type": "string"}},
        "missingDataForSignoff": {"type": "array", "items": {"type": "string"}},
        "recommendedNextTests": {"type": "array", "items": {"type": "string"}},
        "disclaimer": {"type": "string"},
    },
    "required": [
        "executiveSummary",
        "calculatedEvidenceHighlights",
        "aiInterpretation",
        "assumptionsAndLimits",
        "missingDataForSignoff",
        "recommendedNextTests",
        "disclaimer",
    ],
}


async def generate_synthesis_report(
    *,
    computed: dict[str, Any],
    proposer_final: dict[str, Any],
    critic_final: dict[str, Any],
    bypass_cache: bool = False,
) -> dict[str, Any]:
    system_instruction = (
        "You are MatDuel's Engineering Synthesis Reporter (Key 4). "
        "Clearly separate deterministic calculated evidence from AI interpretation, assumptions, and missing data. "
        "Never invent material numbers, test results, or safety certifications."
    )
    prompt = json.dumps(
        {
            "deterministic_summary": computed,
            "proposer_final": proposer_final,
            "critic_final": critic_final,
        },
        indent=2,
    )
    return await call_gemini_json(
        role="safety_report",
        system_instruction=system_instruction,
        prompt_text=f"Produce a structured pre-screening synthesis report:\n{prompt}",
        schema=SUMMARY_SCHEMA,
        cache_payload={"computed": computed, "p": proposer_final, "c": critic_final},
        bypass_cache=bypass_cache,
    )
