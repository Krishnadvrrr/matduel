"""FastAPI entry point mirroring MatDuel's /api/* Gemini endpoints."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from backend.agents import stream_material_debate
from backend.cache import clear_cache
from backend.config import get_role_readiness, load_settings
from backend.diagnostics import analyze_machine_fault
from backend.safety import analyze_workplace_safety
from backend.schemas import (
    BudgetUpdateRequest,
    DebateRequest,
    FaultDiagnosisRequest,
    SafetyAnalysisRequest,
    VerificationDecisionRequest,
)
from backend.usage_manager import get_usage_snapshot, update_budget_settings
from backend.verification import decide_verification, list_verifications

settings = load_settings()
app = FastAPI(title="MatDuel Gemini Backend", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.allowed_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/api/gemini/status")
async def gemini_status() -> dict[str, object]:
    readiness = get_role_readiness()
    connected = all(bool(r["configured"]) for r in readiness.values())
    usage = get_usage_snapshot()
    return {
        "connected": connected,
        "model": load_settings().model,
        "roles": readiness,
        "usage": usage,
    }


@app.get("/api/usage")
async def get_usage() -> dict[str, object]:
    return get_usage_snapshot()


@app.post("/api/usage/budget")
async def update_budget(req: BudgetUpdateRequest) -> dict[str, object]:
    budget = update_budget_settings(
        daily_token_budget=req.daily_token_budget,
        daily_request_budget=req.daily_request_budget,
        max_output_tokens=req.max_output_tokens,
        equal_module_allocation=req.equal_module_allocation,
    )
    return {"budget": budget, "usage": get_usage_snapshot()}


@app.post("/api/cache/clear")
async def clear_gemini_cache() -> dict[str, int]:
    return {"cleared": clear_cache()}


@app.get("/api/verifications")
async def get_verifications() -> dict[str, list[dict[str, object]]]:
    return {"items": list_verifications()}


@app.post("/api/verifications/{verification_id}/decide")
async def post_verification_decision(
    verification_id: str, req: VerificationDecisionRequest
) -> dict[str, object]:
    updated = decide_verification(
        verification_id,
        decision=req.decision,
        reviewer_name=req.reviewer_name,
        reviewer_note=req.reviewer_note,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Verification record not found.")
    return {"item": updated}


@app.post("/api/materials/debate/stream")
async def materials_debate_stream(req: DebateRequest) -> StreamingResponse:
    return StreamingResponse(
        stream_material_debate(req),
        media_type="application/x-ndjson",
    )


@app.post("/api/diagnostics/analyze")
async def diagnostics_analyze(req: FaultDiagnosisRequest) -> dict[str, object]:
    try:
        return await analyze_machine_fault(req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/safety/analyze")
async def safety_analyze(req: SafetyAnalysisRequest) -> dict[str, object]:
    try:
        return await analyze_workplace_safety(req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
