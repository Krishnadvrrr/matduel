"""Pydantic schemas for FastAPI endpoints and structured Gemini outputs."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class PartSpecPayload(BaseModel):
    part_type: str = Field(default="battery tray", min_length=2, max_length=80)
    width_b_m: float = Field(default=1.4, gt=0.05, le=10.0)
    length_L_m: float = Field(default=2.0, gt=0.05, le=10.0)
    required_stiffness_N_m: float = Field(default=5e5, gt=10.0, le=1e10)
    applied_load_F_N: float = Field(default=2500.0, gt=1.0, le=1e7)
    max_mass_kg: float = Field(default=80.0, gt=0.1, le=5000.0)
    max_cost_inr: float = Field(default=60000.0, gt=100.0, le=1e8)
    annual_volume: int = Field(default=50000, ge=100, le=5_000_000)
    joined_to: str = Field(default="mild steel", min_length=2, max_length=80)
    weight_mass: float = Field(default=0.4, ge=0.0, le=1.0)
    weight_cost: float = Field(default=0.35, ge=0.0, le=1.0)
    weight_repair: float = Field(default=0.25, ge=0.0, le=1.0)


class DebateRequest(BaseModel):
    spec: PartSpecPayload
    n_mc_runs: int = Field(default=10000, ge=500, le=50000)
    seed: int = Field(default=42, ge=0, le=999999)
    max_rounds: int = Field(default=2, ge=1, le=2)
    bypass_cache: bool = False


class ImagePayload(BaseModel):
    mime_type: str
    data_base64: str


class FaultDiagnosisRequest(BaseModel):
    machine_type: str = Field(..., min_length=2, max_length=120)
    symptoms: str = Field(..., min_length=5, max_length=2000)
    sensor_notes: str = Field(default="", max_length=1200)
    operating_context: str = Field(default="", max_length=800)
    image: ImagePayload | None = None
    bypass_cache: bool = False


class SafetyAnalysisRequest(BaseModel):
    work_area: str = Field(..., min_length=2, max_length=120)
    process_description: str = Field(..., min_length=5, max_length=2000)
    materials_present: str = Field(default="", max_length=1000)
    existing_controls: str = Field(default="", max_length=1000)
    image: ImagePayload | None = None
    bypass_cache: bool = False


class BudgetUpdateRequest(BaseModel):
    daily_token_budget: int = Field(ge=1000, le=50_000_000)
    daily_request_budget: int = Field(ge=10, le=100_000)
    max_output_tokens: int = Field(ge=128, le=4096)
    equal_module_allocation: bool = False


class VerificationDecisionRequest(BaseModel):
    decision: Literal["approved", "revision_requested", "rejected"]
    reviewer_name: str = Field(default="Lead Engineer", min_length=2, max_length=100)
    reviewer_note: str = Field(default="", max_length=1000)
