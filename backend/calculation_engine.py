"""Deterministic engineering calculation engine wrapper reusing core/ physics modules."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.schemas import PartSpecPayload
from core.agents import run_matduel
from core.critic_rules import load_critic_rules
from core.materials import load_materials

PLACEHOLDER_CTE_PER_K: dict[str, float] = {
    "mild steel": 12e-6,
    "high-strength steel": 11.5e-6,
    "aluminium 5052": 23.8e-6,
    "6061-T6": 23.6e-6,
    "7075-T6": 23.4e-6,
    "magnesium AZ31": 26e-6,
    "titanium Ti-6Al-4V": 8.6e-6,
    "CFRP": 2.0e-6,
}

THERMAL_DELTA_T_K = 80.0


def evaluate_deterministic(spec_payload: PartSpecPayload, n_mc_runs: int, seed: int) -> dict[str, Any]:
    root = Path(__file__).resolve().parent.parent
    materials = load_materials(root / "data" / "materials.csv")
    rules = load_critic_rules(root / "data" / "critic_rules.json")

    spec_dict = {
        "part_type": spec_payload.part_type,
        "b": spec_payload.width_b_m,
        "L": spec_payload.length_L_m,
        "S_req": spec_payload.required_stiffness_N_m,
        "F": spec_payload.applied_load_F_N,
        "max_mass": spec_payload.max_mass_kg,
        "max_cost": spec_payload.max_cost_inr,
        "volume": spec_payload.annual_volume,
        "joined_to": spec_payload.joined_to,
        "w_mass": spec_payload.weight_mass,
        "w_cost": spec_payload.weight_cost,
        "w_repair": spec_payload.weight_repair,
    }

    output = run_matduel(materials, rules, spec_dict, use_critic=True, n_mc_runs=n_mc_runs, seed=seed)
    winner = output["winner"]
    if winner:
        mat = winner["material"]
        cte = PLACEHOLDER_CTE_PER_K.get(mat["name"], 15e-6)
        thermal_exp_mm = cte * spec_payload.length_L_m * THERMAL_DELTA_T_K * 1000.0
        deflection_mm = (spec_payload.applied_load_F_N / spec_payload.required_stiffness_N_m) * 1000.0
        mu_r = mat["yield_MPa"] * mat["weld_knockdown"]
        sigma_s = max(1e-6, winner["sigma_applied_MPa"])
        fos = mu_r / sigma_s
    else:
        thermal_exp_mm = 0.0
        deflection_mm = 0.0
        fos = 0.0

    return {
        "winner": winner["material"]["name"] if winner else None,
        "score": round(float(winner["score"]), 4) if winner else 0.0,
        "pBest": round(float(winner["p_best"]), 4) if winner else 0.0,
        "massKg": round(float(winner["mass_kg"]), 3) if winner else 0.0,
        "costInr": round(float(winner["cost"]["total"]), 2) if winner else 0.0,
        "deflectionMm": round(deflection_mm, 3),
        "thermalExpansionMm": round(thermal_exp_mm, 3),
        "factorOfSafety": round(fos, 3),
        "beta": round(float(winner["reliability"]["beta"]), 3) if winner else None,
        "pfAnalytical": float(winner["reliability"]["pf_analytical"]) if winner else 1.0,
        "pfMc": float(winner["reliability"]["pf_mc"]) if winner else 1.0,
        "surv": round(float(winner["surv"]), 4) if winner else 0.0,
        "stopReason": output["stop_reason"],
        "candidates": [
            {
                "name": c["material"]["name"],
                "feasible": c["feasible"],
                "massKg": round(float(c["mass_kg"]), 2),
                "costInr": round(float(c["cost"]["total"]), 0),
                "score": round(float(c["score"]), 3),
                "surv": round(float(c["surv"]), 3),
                "pBest": round(float(c["p_best"]), 3),
                "activeFlaws": [f["id"] for f in c["flaws"]],
            }
            for c in output["ranked"][:8]
        ],
    }
