"""FastAPI backend serving the MatDuel Stitch desktop frontend and math API.

Connects the custom HTML/CSS/JS frontend in `web/` directly to the deterministic
MatDuel pipeline in `core/`. Supports 100% offline rule-based mode plus optional
OpenAI-compatible LLM prose rewriting.

Run standalone (browser mode):
    uvicorn server:app --host 127.0.0.1 --port 8000
Or as a native desktop app:
    python desktop.py
"""

from __future__ import annotations

import io
import math
import os
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import config
from core.agents import BattleResult, run_battle
from core.critic_rules import load_critic_rules
from core.gemini_pool import get_gemini_pool, save_gemini_keys_to_env
from core.materials import Material, PartSpec, load_materials
from core.reliability import monte_carlo_failure_probability
from core.scoring import CandidateEvaluation, evaluations_to_dataframe, normalize_weights
from eval import run_benchmark

WEB_DIR = Path(__file__).resolve().parent / "web"

app = FastAPI(title="MatDuel API", version="1.0.0")


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------
class CustomMaterialPayload(BaseModel):
    name: str
    density_kg_m3: float = Field(gt=0)
    E_GPa: float = Field(gt=0)
    yield_MPa: float = Field(gt=0)
    yield_cov: float = Field(default=0.08, ge=0)
    price_inr_per_kg: float = Field(ge=0)
    scrap_fraction: float = Field(default=0.12, ge=0)
    weld_knockdown: float = Field(default=0.75, gt=0, le=1.0)
    weld_cov: float = Field(default=0.08, ge=0)
    galvanic_potential_V: float = -0.60
    repair_cost_factor: float = Field(default=1.5, ge=0)
    p_damage: float = Field(default=0.08, ge=0, le=1.0)
    source_note: str = "USER_CUSTOM - unverified input"


class WeightsPayload(BaseModel):
    weight: float = Field(default=0.45, ge=0)
    cost: float = Field(default=0.35, ge=0)
    joining_repair: float = Field(default=0.20, ge=0)


class RunRequest(BaseModel):
    part_type: str = "Battery Tray"
    component_name: str = "EV battery tray"
    width_m: float = Field(default=1.20, gt=0)
    length_m: float = Field(default=1.60, gt=0)
    stiffness_n_per_m: float = Field(default=20_000.0, gt=0)
    load_n: float = Field(default=2_500.0, ge=0)
    max_mass_kg: float = Field(default=55.0, gt=0)
    max_cost_inr: float = Field(default=25_000.0, gt=0)
    annual_volume: int = Field(default=100_000, ge=1)
    joined_to: str = "Mild Steel"
    weights: WeightsPayload = Field(default_factory=WeightsPayload)
    selected_materials: Optional[List[str]] = None
    custom_materials: List[CustomMaterialPayload] = Field(default_factory=list)
    mc_runs: int = Field(default=config.DEFAULT_MC_RUNS, ge=100, le=config.MAX_MC_RUNS)
    seed: int = Field(default=config.DEFAULT_SEED, ge=0)
    use_critic: bool = True
    run_baseline_compare: bool = True
    use_llm: bool = False
    survival_threshold: float = Field(default=config.SURVIVAL_THRESHOLD, ge=0.0, le=1.0)
    galvanic_a: float = Field(default=config.GALVANIC_LOGISTIC_A, gt=0)
    galvanic_dE0: float = Field(default=config.GALVANIC_LOGISTIC_DE0, ge=0)


class BenchmarkRequest(BaseModel):
    mc_runs: int = Field(default=1000, ge=100, le=10_000)
    seed: int = Field(default=config.DEFAULT_SEED, ge=0)


class GeminiKeysPayload(BaseModel):
    keys: List[str] = Field(default_factory=list, max_length=4)
    model: Optional[str] = None


# ---------------------------------------------------------------------------
# Serialization helpers
# ---------------------------------------------------------------------------
def _clean_float(value: float) -> Any:
    """Convert inf/nan to JSON-safe representation."""
    if isinstance(value, (float, np.floating)):
        if math.isinf(value):
            return "inf" if value > 0 else "-inf"
        if math.isnan(value):
            return None
        return float(value)
    return value


def _serialize_material(mat: Material) -> Dict[str, Any]:
    return {
        **asdict(mat),
        "density_g_cm3": round(mat.density_kg_m3 / 1000.0, 2),
        "embodied_co2_kg_per_kg": config.EMBODIED_CO2_KG_PER_KG.get(
            mat.name, config.DEFAULT_EMBODIED_CO2
        ),
        "is_placeholder": "placeholder" in mat.source_note.lower(),
        "is_anisotropic": "cfrp" in mat.name.lower() or "carbon" in mat.name.lower(),
    }


def _serialize_evaluation(ev: CandidateEvaluation, rank: int, is_winner: bool) -> Dict[str, Any]:
    verdict = (
        "Recommended"
        if is_winner and ev.status == "eligible"
        else ("Eligible" if ev.status == "eligible" else "Rejected")
    )
    return {
        "rank": rank,
        "name": ev.material.name,
        "status": ev.status,
        "verdict": verdict,
        "is_pareto": ev.is_pareto,
        "thickness_mm": round(ev.physics.thickness_m * 1000.0, 2),
        "mass_kg": round(ev.physics.mass_kg, 2),
        "ashby_index": round(ev.physics.ashby_index, 1),
        "sigma_applied_MPa": round(ev.physics.sigma_applied_MPa, 2),
        "cost": {
            "total_inr": round(ev.cost.total_cost_inr, 0),
            "material_inr": round(ev.cost.material_cost_inr, 0),
            "process_inr": round(ev.cost.process_cost_inr, 0),
            "tooling_amortized_inr": round(ev.cost.tooling_amortized_inr, 0),
            "join_inr": round(ev.cost.join_cost_inr, 0),
            "expected_repair_inr": round(ev.cost.expected_repair_cost_inr, 0),
            "mitigation_inr": round(ev.cost.mitigation_cost_inr, 0),
        },
        "reliability": {
            "mu_R_MPa": round(ev.reliability.mu_R_MPa, 2),
            "sigma_R_MPa": round(ev.reliability.sigma_R_MPa, 2),
            "mu_S_MPa": round(ev.reliability.mu_S_MPa, 2),
            "sigma_S_MPa": round(ev.reliability.sigma_S_MPa, 2),
            "beta": _clean_float(round(ev.reliability.beta, 3)) if not math.isinf(ev.reliability.beta) else "inf",
            "pf_analytical": _clean_float(ev.reliability.pf_analytical),
            "pf_mc": _clean_float(ev.reliability.pf_mc),
            "reliability": round(ev.reliability.reliability, 5),
        },
        "critic": {
            "galvanic_diff_V": round(ev.critic.galvanic_diff_V, 2),
            "p_galvanic": round(ev.critic.p_galvanic, 4),
            "survival": round(ev.critic.survival, 4),
            "main_risk": ev.critic.main_risk,
            "flaws": [
                {
                    "rule_id": f.rule_id,
                    "name": f.name,
                    "base_p_k": round(f.base_p_k, 3),
                    "effective_p_k": round(f.effective_p_k, 3),
                    "explanation": f.explanation,
                    "mitigation": f.mitigation,
                    "mitigation_cost_inr": f.mitigation_cost_inr,
                    "mitigation_p_reduction": f.mitigation_p_reduction,
                    "mitigated": f.mitigated,
                    "is_galvanic": f.is_galvanic,
                }
                for f in ev.critic.flaws
            ],
        },
        "norm_mass": round(ev.norm_mass, 4),
        "norm_cost": round(ev.norm_cost, 4),
        "norm_joining_repair": round(ev.norm_joining_repair, 4),
        "weighted_utility": round(ev.weighted_utility, 4),
        "final_score": round(ev.final_score, 4),
        "p_best": round(ev.p_best, 4),
        "join_method": ev.join_method,
        "applied_mitigations": list(ev.applied_mitigations),
        "rejection_reason": ev.rejection_reason,
    }


def _build_histogram_data(winner: Optional[CandidateEvaluation], n_samples: int, seed: int) -> Optional[Dict[str, Any]]:
    """Compute binned strength vs load Monte Carlo histogram arrays for offline SVG plotting."""
    if winner is None:
        return None
    sample_count = min(n_samples, 20_000)
    pf_mc, R, S = monte_carlo_failure_probability(
        mu_R_MPa=winner.reliability.mu_R_MPa,
        sigma_R_MPa=winner.reliability.sigma_R_MPa,
        mu_S_MPa=winner.reliability.mu_S_MPa,
        sigma_S_MPa=winner.reliability.sigma_S_MPa,
        n_samples=sample_count,
        seed=seed,
        return_samples=True,
    )
    if R is None or S is None:
        return None

    low = float(min(np.min(R), np.min(S)))
    high = float(max(np.max(R), np.max(S)))
    if high - low <= 1e-6:
        high = low + 1.0
    bins = np.linspace(low, high, 42)
    r_counts, _ = np.histogram(R, bins=bins)
    s_counts, _ = np.histogram(S, bins=bins)
    centers = 0.5 * (bins[:-1] + bins[1:])
    return {
        "material": winner.material.name,
        "sample_count": sample_count,
        "pf_mc": float(pf_mc),
        "mu_R_MPa": round(winner.reliability.mu_R_MPa, 2),
        "mu_S_MPa": round(winner.reliability.mu_S_MPa, 2),
        "beta": _clean_float(round(winner.reliability.beta, 2)) if not math.isinf(winner.reliability.beta) else "inf",
        "x_min": round(low, 2),
        "x_max": round(high, 2),
        "bin_centers": [round(float(c), 2) for c in centers],
        "r_counts": [int(c) for c in r_counts],
        "s_counts": [int(c) for c in s_counts],
    }


def _resolve_materials_and_spec(req: RunRequest) -> tuple[List[Material], PartSpec, Dict[str, float]]:
    base_materials = load_materials()
    custom_objs = [
        Material(
            name=cm.name.strip(),
            density_kg_m3=cm.density_kg_m3,
            E_GPa=cm.E_GPa,
            yield_MPa=cm.yield_MPa,
            yield_cov=cm.yield_cov,
            price_inr_per_kg=cm.price_inr_per_kg,
            scrap_fraction=cm.scrap_fraction,
            weld_knockdown=cm.weld_knockdown,
            weld_cov=cm.weld_cov,
            galvanic_potential_V=cm.galvanic_potential_V,
            repair_cost_factor=cm.repair_cost_factor,
            p_damage=cm.p_damage,
            source_note=cm.source_note,
        )
        for cm in req.custom_materials
        if cm.name.strip()
    ]
    all_materials = base_materials + custom_objs

    if req.selected_materials:
        selected_set = set(req.selected_materials)
        # Always retain joined_to material in the lookup list if the user unchecked it
        filtered = [m for m in all_materials if m.name in selected_set]
        if not filtered:
            raise HTTPException(status_code=400, detail="Select at least one material candidate.")
        joined_match = [m for m in all_materials if m.name == req.joined_to]
        if joined_match and joined_match[0].name not in {m.name for m in filtered}:
            filtered.append(joined_match[0])
            # Track that joined_to was only added for galvanic reference? Actually keep user subset clean:
            # for simplicity we score the filtered list and note it.
        candidate_materials = filtered
    else:
        candidate_materials = all_materials

    # Ensure joined_to exists in candidate_materials
    if not any(m.name == req.joined_to for m in candidate_materials):
        fallback_joined = candidate_materials[0].name
    else:
        fallback_joined = req.joined_to

    spec = PartSpec(
        part_type=req.part_type,
        width_m=req.width_m,
        length_m=req.length_m,
        stiffness_n_per_m=req.stiffness_n_per_m,
        load_n=req.load_n,
        max_mass_kg=req.max_mass_kg,
        max_cost_inr=req.max_cost_inr,
        annual_volume=req.annual_volume,
        joined_to=fallback_joined,
    )
    weights = normalize_weights(req.weights.model_dump())
    return candidate_materials, spec, weights


def _build_markdown_report(
    req: RunRequest,
    spec: PartSpec,
    weights: Dict[str, float],
    battle: BattleResult,
    df: pd.DataFrame,
    baseline_winner: Optional[str],
) -> str:
    winner = battle.winner
    lines = [
        "# MatDuel Pre-Screening Report",
        "",
        f"> **{config.DISCLAIMER_TEXT}**",
        "",
        "## Part Specification",
        f"- **Component:** {req.component_name} ({spec.part_type})",
        f"- **Dimensions (L x b):** {spec.length_m * 1000:.0f} mm x {spec.width_m * 1000:.0f} mm",
        f"- **Required bending stiffness S:** {spec.stiffness_n_per_m:,.0f} N/m",
        f"- **Applied central load F:** {spec.load_n:,.0f} N",
        f"- **Constraints:** Mass <= {spec.max_mass_kg:.1f} kg | Cost <= INR {spec.max_cost_inr:,.0f}",
        f"- **Annual volume:** {spec.annual_volume:,}",
        f"- **Joined-to material:** {spec.joined_to}",
        (
            f"- **Normalized weights:** weight={weights['weight']:.2f}, "
            f"cost={weights['cost']:.2f}, joining/repair={weights['joining_repair']:.2f}"
        ),
        f"- **Mode:** {'Two-agent (Proposer vs Critic)' if battle.use_critic else 'Single-agent baseline'} ({battle.llm_status})",
        "",
        "## Recommendation",
    ]
    if winner is not None:
        beta_str = "inf" if math.isinf(winner.reliability.beta) else f"{winner.reliability.beta:.2f}"
        lines.extend(
            [
                f"- **Winner:** {winner.material.name}",
                f"- **Recommended joining method:** {winner.join_method}",
                f"- **Mass:** {winner.physics.mass_kg:.2f} kg (thickness {winner.physics.thickness_m*1000:.2f} mm, Ashby {winner.physics.ashby_index:.1f})",
                f"- **Total cost:** INR {winner.cost.total_cost_inr:,.0f}",
                f"- **Reliability:** beta={beta_str}, Pf(analytical)={winner.reliability.pf_analytical:.4e}, Pf(MC)={winner.reliability.pf_mc:.4e}",
                f"- **Critic survival:** {winner.critic.survival:.3f}",
                f"- **Confidence P(best):** {winner.p_best*100:.1f}% ({battle.mc_result.n_runs:,} MC runs)",
                f"- **Judge stop reason:** {battle.stopped_reason}",
            ]
        )
        if baseline_winner:
            lines.append(f"- **Single-agent baseline winner (no critic):** {baseline_winner}")
    else:
        lines.append("- **Winner:** None (all candidates rejected by mass or cost constraints).")

    lines.extend(["", "## Ranked Candidates", ""])
    cols = ["Rank", "Material", "Verdict", "Mass (kg)", "Total Cost (INR)", "Beta", "Surv", "Final Score", "P(best)", "Main Risk"]
    lines.append("| " + " | ".join(cols) + " |")
    lines.append("| " + " | ".join(["---"] * len(cols)) + " |")
    for _, row in df[cols].iterrows():
        lines.append("| " + " | ".join(str(row[c]) for c in cols) + " |")

    lines.extend(["", "## Why Not the Others", ""])
    winner_name = winner.material.name if winner else None
    for ev in battle.final_evaluations:
        if ev.material.name == winner_name:
            continue
        if ev.status == "rejected":
            lines.append(f"- **{ev.material.name} (Rejected):** {ev.rejection_reason}")
        else:
            lines.append(
                f"- **{ev.material.name} (Eligible runner-up):** Score {ev.final_score:.4f}, "
                f"Surv {ev.critic.survival:.3f}, main risk: {ev.critic.main_risk}"
            )

    lines.extend(["", "## Battle Log", ""])
    for r in battle.rounds:
        lines.append(f"### Round {r.round_num}")
        lines.append(f"- **Proposer:** {r.proposer_message.text}")
        lines.append(f"- **Critic:** {r.critic_message.text}")
        if r.mitigation_action:
            lines.append(f"- **Mitigation:** {r.mitigation_action}")
        if r.stopped_reason:
            lines.append(f"- **Judge:** {r.stopped_reason}")
        lines.append("")

    lines.append(
        "*Note: Material properties, cost figures, embodied carbon, and flaw probabilities "
        "include PLACEHOLDER defaults and must be replaced with cited data before engineering sign-off.*"
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "app": "MatDuel"}


@app.get("/api/init")
def init_data() -> Dict[str, Any]:
    materials = load_materials()
    rules = load_critic_rules()
    pool = get_gemini_pool()
    gemini_snap = pool.status_snapshot()
    llm_key_present = bool(
        gemini_snap["configured"] or os.getenv(config.DEFAULT_LLM_ENV_VAR, "").strip()
    )
    return {
        "disclaimer": config.DISCLAIMER_TEXT,
        "defaults": {
            "seed": config.DEFAULT_SEED,
            "mc_runs": config.DEFAULT_MC_RUNS,
            "min_mc_runs": config.MIN_MC_RUNS,
            "max_mc_runs": config.MAX_MC_RUNS,
            "load_cov": config.LOAD_COV,
            "survival_threshold": config.SURVIVAL_THRESHOLD,
            "max_rounds": config.MAX_BATTLE_ROUNDS,
            "galvanic_a": config.GALVANIC_LOGISTIC_A,
            "galvanic_dE0": config.GALVANIC_LOGISTIC_DE0,
            "weights": config.DEFAULT_WEIGHTS,
            "llm_env_var": config.DEFAULT_LLM_ENV_VAR,
            "llm_key_present": llm_key_present,
            "llm_model": gemini_snap["model"],
        },
        "gemini": gemini_snap,
        "presets": {k: asdict(v) for k, v in config.PART_PRESETS.items()},
        "materials": [_serialize_material(m) for m in materials],
        "rules": [asdict(r) for r in rules],
    }


@app.get("/api/gemini/status")
def gemini_status() -> Dict[str, Any]:
    return get_gemini_pool().status_snapshot()


@app.post("/api/gemini/keys")
def update_gemini_keys(payload: GeminiKeysPayload) -> Dict[str, Any]:
    cleaned = [k.strip() for k in payload.keys if k and k.strip()][:4]
    persisted = True
    note = ""
    try:
        save_gemini_keys_to_env(cleaned, model=payload.model)
    except OSError:
        # Read-only serverless filesystem (e.g. Vercel): apply in memory for this instance
        persisted = False
        note = (
            "Read-only filesystem detected (serverless host). Keys applied in memory only — "
            "set GEMINI_API_KEY_1..4 in Vercel Environment Variables for permanent storage."
        )
    pool = get_gemini_pool()
    pool.reload(keys=cleaned, model=payload.model)
    snap = pool.status_snapshot()
    snap["persisted_to_env"] = persisted
    if note:
        snap["note"] = note
    return snap


@app.post("/api/gemini/reset")
def reset_gemini_keys() -> Dict[str, Any]:
    pool = get_gemini_pool()
    pool.reset_health()
    return pool.status_snapshot()


@app.post("/api/gemini/test")
def test_gemini_keys() -> Dict[str, Any]:
    pool = get_gemini_pool()
    if not pool.has_keys:
        raise HTTPException(status_code=400, detail="No Gemini API keys configured yet.")
    results = pool.test_all_keys()
    return {
        "results": results,
        "status": pool.status_snapshot(),
    }


@app.post("/api/run")
def run_simulation(req: RunRequest) -> Dict[str, Any]:
    materials, spec, weights = _resolve_materials_and_spec(req)
    rules = load_critic_rules()

    # Temporarily apply user-tuned galvanic parameters without mutating global config permanently
    old_a, old_de0 = config.GALVANIC_LOGISTIC_A, config.GALVANIC_LOGISTIC_DE0
    try:
        config.GALVANIC_LOGISTIC_A = req.galvanic_a
        config.GALVANIC_LOGISTIC_DE0 = req.galvanic_dE0

        battle = run_battle(
            materials=materials,
            spec=spec,
            rules=rules,
            weights=weights,
            use_critic=req.use_critic,
            survival_threshold=req.survival_threshold,
            mc_runs=req.mc_runs,
            seed=req.seed,
            use_llm=req.use_llm,
        )

        baseline_info = None
        if req.use_critic and req.run_baseline_compare:
            baseline = run_battle(
                materials=materials,
                spec=spec,
                rules=rules,
                weights=weights,
                use_critic=False,
                mc_runs=min(req.mc_runs, 2000),
                seed=req.seed,
                use_llm=False,
            )
            baseline_info = {
                "winner_name": baseline.winner.material.name if baseline.winner else None,
                "winner_score": round(baseline.winner.final_score, 4) if baseline.winner else None,
                "flipped_by_critic": bool(
                    baseline.winner
                    and battle.winner
                    and baseline.winner.material.name != battle.winner.material.name
                ),
            }
    finally:
        config.GALVANIC_LOGISTIC_A = old_a
        config.GALVANIC_LOGISTIC_DE0 = old_de0

    winner_name = battle.winner.material.name if battle.winner else None
    serialized_evals = [
        _serialize_evaluation(ev, rank=i + 1, is_winner=(ev.material.name == winner_name and i == 0))
        for i, ev in enumerate(battle.final_evaluations)
    ]

    rounds_out = []
    for r in battle.rounds:
        leader_out = None
        if r.leader is not None:
            leader_out = {
                "name": r.leader.material.name,
                "norm_mass": round(r.leader.norm_mass, 3),
                "norm_cost": round(r.leader.norm_cost, 3),
                "norm_joining_repair": round(r.leader.norm_joining_repair, 3),
                "reliability": round(r.leader.reliability.reliability, 4),
                "survival": round(r.leader.critic.survival, 4),
                "risk_health": round(r.leader.reliability.reliability * r.leader.critic.survival, 4),
                "final_score": round(r.leader.final_score, 4),
            }
        rounds_out.append(
            {
                "round_num": r.round_num,
                "leader": leader_out,
                "proposer": asdict(r.proposer_message),
                "critic": asdict(r.critic_message),
                "mitigation_action": r.mitigation_action,
                "stopped_reason": r.stopped_reason,
            }
        )

    winner_eval = battle.winner
    est_deflection_mm = round((spec.load_n / spec.stiffness_n_per_m) * 1000.0, 2)
    winner_seed = req.seed
    if winner_eval is not None:
        for idx, mat in enumerate(materials):
            if mat.name == winner_eval.material.name:
                winner_seed = req.seed + idx
                break
    histogram = _build_histogram_data(winner_eval, n_samples=req.mc_runs, seed=winner_seed)

    df = evaluations_to_dataframe(battle.final_evaluations)
    csv_text = df.to_csv(index=False)
    markdown_report = _build_markdown_report(
        req=req,
        spec=spec,
        weights=weights,
        battle=battle,
        df=df,
        baseline_winner=baseline_info["winner_name"] if baseline_info else None,
    )

    return {
        "spec": {
            **asdict(spec),
            "component_name": req.component_name,
            "est_deflection_mm": est_deflection_mm,
            "weights": weights,
            "mc_runs": req.mc_runs,
            "seed": req.seed,
        },
        "mode": {
            "use_critic": battle.use_critic,
            "llm_used": battle.llm_used,
            "llm_status": battle.llm_status,
            "stopped_reason": battle.stopped_reason,
        },
        "gemini": get_gemini_pool().status_snapshot(),
        "winner": _serialize_evaluation(winner_eval, 1, True) if winner_eval else None,
        "baseline": baseline_info,
        "evaluations": serialized_evals,
        "rounds": rounds_out,
        "histogram": histogram,
        "exports": {
            "csv": csv_text,
            "markdown": markdown_report,
        },
    }


@app.post("/api/benchmark")
def benchmark_endpoint(req: BenchmarkRequest) -> Dict[str, Any]:
    df = run_benchmark(mc_runs=req.mc_runs, seed=req.seed)
    total = len(df)
    base_hits = int(df["Baseline OK"].sum())
    duel_hits = int(df["MatDuel OK"].sum())
    return {
        "total": total,
        "baseline_hits": base_hits,
        "baseline_accuracy_pct": round(100.0 * base_hits / max(total, 1), 1),
        "duel_hits": duel_hits,
        "duel_accuracy_pct": round(100.0 * duel_hits / max(total, 1), 1),
        "cases": df.to_dict(orient="records"),
    }


# ---------------------------------------------------------------------------
# Static frontend routes
# ---------------------------------------------------------------------------
if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    index_path = WEB_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend web/index.html not found.")
    return FileResponse(str(index_path))
