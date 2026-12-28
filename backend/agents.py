"""Two-agent Gemini Proposer/Critic adversarial debate orchestrator (Keys 1 & 2)."""

from __future__ import annotations

import json
from typing import Any, AsyncIterator

from backend.calculation_engine import evaluate_deterministic
from backend.config import load_settings
from backend.gemini_client import call_gemini_json
from backend.reports import generate_synthesis_report
from backend.schemas import DebateRequest
from backend.verification import create_verification_record

PROPOSER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "recommendedMaterial": {"type": "string"},
        "runnerUpCandidates": {"type": "array", "items": {"type": "string"}},
        "manufacturingFeasibility": {"type": "string"},
        "thermalMechanicalAnalysis": {"type": "string"},
        "costWeightTradeoff": {"type": "string"},
        "evidenceUsed": {"type": "array", "items": {"type": "string"}},
        "proposedMitigations": {"type": "array", "items": {"type": "string"}},
        "assumptions": {"type": "array", "items": {"type": "string"}},
        "missingData": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "recommendedMaterial",
        "runnerUpCandidates",
        "manufacturingFeasibility",
        "thermalMechanicalAnalysis",
        "costWeightTradeoff",
        "evidenceUsed",
        "proposedMitigations",
        "assumptions",
        "missingData",
    ],
}

CRITIC_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "challengedMaterial": {"type": "string"},
        "overallAssessment": {"type": "string"},
        "overlookedFailureModes": {"type": "array", "items": {"type": "string"}},
        "manufacturingLimitations": {"type": "array", "items": {"type": "string"}},
        "corrosionAndJoiningRisks": {"type": "array", "items": {"type": "string"}},
        "unsupportedAssumptions": {"type": "array", "items": {"type": "string"}},
        "missingEngineeringData": {"type": "array", "items": {"type": "string"}},
        "suggestedAlternatives": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "challengedMaterial",
        "overallAssessment",
        "overlookedFailureModes",
        "manufacturingLimitations",
        "corrosionAndJoiningRisks",
        "unsupportedAssumptions",
        "missingEngineeringData",
        "suggestedAlternatives",
    ],
}


def _event(payload: dict[str, Any]) -> str:
    return json.dumps(payload) + "\n"


async def stream_material_debate(req: DebateRequest) -> AsyncIterator[str]:
    settings = load_settings()
    rounds = max(1, min(req.max_rounds, settings.max_debate_rounds))

    yield _event({"type": "stage", "stage": "Validating inputs", "detail": "Checking engineering bounds and units."})
    yield _event({"type": "stage", "stage": "Performing calculations", "detail": "Running deterministic physics, reliability, and Monte Carlo."})

    computed = evaluate_deterministic(req.spec, req.n_mc_runs, req.seed)
    spec_dict = req.spec.model_dump()

    total_tokens = 0
    cached_steps = 0

    yield _event({"type": "stage", "stage": "Consulting Proposer", "detail": "Calling Gemini Proposer agent (Key 1)."})
    p1 = await call_gemini_json(
        role="proposer",
        system_instruction=(
            "You are MatDuel's Proposer Agent (Key 1). Interpret component requirements and cite only provided deterministic numbers. "
            "Never invent test results or safety certifications."
        ),
        prompt_text=f"Spec:\n{json.dumps(spec_dict)}\nCalculated Results:\n{json.dumps(computed)}",
        schema=PROPOSER_SCHEMA,
        cache_payload={"phase": "p1", "spec": spec_dict, "computed": computed},
        bypass_cache=req.bypass_cache,
    )
    total_tokens += p1["totalTokens"]
    cached_steps += 1 if p1["cached"] else 0

    yield _event({"type": "stage", "stage": "Consulting Critic", "detail": "Calling Gemini Critic agent (Key 2)."})
    c1 = await call_gemini_json(
        role="critic",
        system_instruction=(
            "You are MatDuel's independent Critic Agent (Key 2). Attack the Proposer's recommendation: failure modes, "
            "corrosion, joining, manufacturing limits, unsupported assumptions, and missing data."
        ),
        prompt_text=f"Spec:\n{json.dumps(spec_dict)}\nComputed:\n{json.dumps(computed)}\nProposer:\n{json.dumps(p1['data'])}",
        schema=CRITIC_SCHEMA,
        cache_payload={"phase": "c1", "spec": spec_dict, "computed": computed, "p1": p1["data"]},
        bypass_cache=req.bypass_cache,
    )
    total_tokens += c1["totalTokens"]
    cached_steps += 1 if c1["cached"] else 0

    p_final = p1
    c_final = c1
    p_rev_data = None
    c_fin_data = None

    if rounds >= 2:
        yield _event({"type": "stage", "stage": "Evaluating objections", "detail": "Running revision round (Proposer + Critic)."})
        p_final = await call_gemini_json(
            role="proposer",
            system_instruction="Revise your material recommendation and mitigations to address each Critic objection using only calculated evidence.",
            prompt_text=f"Spec:\n{json.dumps(spec_dict)}\nComputed:\n{json.dumps(computed)}\nCritic:\n{json.dumps(c1['data'])}",
            schema=PROPOSER_SCHEMA,
            cache_payload={"phase": "p2", "spec": spec_dict, "c1": c1["data"]},
            bypass_cache=req.bypass_cache,
        )
        p_rev_data = p_final["data"]
        total_tokens += p_final["totalTokens"]
        cached_steps += 1 if p_final["cached"] else 0

        c_final = await call_gemini_json(
            role="critic",
            system_instruction="Perform final adversarial evaluation of the revised proposal and highlight remaining gaps.",
            prompt_text=f"Spec:\n{json.dumps(spec_dict)}\nRevised:\n{json.dumps(p_rev_data)}\nComputed:\n{json.dumps(computed)}",
            schema=CRITIC_SCHEMA,
            cache_payload={"phase": "c2", "spec": spec_dict, "p2": p_rev_data},
            bypass_cache=req.bypass_cache,
        )
        c_fin_data = c_final["data"]
        total_tokens += c_final["totalTokens"]
        cached_steps += 1 if c_final["cached"] else 0

    yield _event({"type": "stage", "stage": "Generating recommendations", "detail": "Synthesizing evidence-based summary report (Key 4)."})
    summary = await generate_synthesis_report(
        computed=computed,
        proposer_final=p_final["data"],
        critic_final=c_final["data"],
        bypass_cache=req.bypass_cache,
    )
    total_tokens += summary["totalTokens"]
    cached_steps += 1 if summary["cached"] else 0

    yield _event({"type": "stage", "stage": "Awaiting human verification", "detail": "Logging run to human engineering review queue."})
    ver = create_verification_record(
        module="materials",
        title=f"{req.spec.part_type} -> {computed['winner'] or 'No feasible candidate'}",
        summary=summary["data"]["executiveSummary"],
        payload={"spec": spec_dict, "computedSummary": computed, "report": summary["data"]},
    )

    yield _event(
        {
            "type": "result",
            "result": {
                "verificationId": ver["id"],
                "model": settings.model,
                "roundsCompleted": rounds,
                "computedSummary": computed,
                "proposerInitial": p1["data"],
                "criticInitial": c1["data"],
                "proposerRevision": p_rev_data,
                "criticFinal": c_fin_data,
                "summaryReport": summary["data"],
                "tokenUsage": {
                    "proposerCalls": 2 if rounds >= 2 else 1,
                    "criticCalls": 2 if rounds >= 2 else 1,
                    "reportCalls": 1,
                    "totalTokens": total_tokens,
                    "cachedSteps": cached_steps,
                },
                "keySources": {
                    "proposer": p1["keySource"],
                    "critic": c1["keySource"],
                    "report": summary["keySource"],
                },
            },
        }
    )
