"""Normalization, composite scoring, constraint rejection, and Pareto front."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Set, Tuple

import numpy as np
import pandas as pd

import config
from core.cost import CostBreakdown, compute_total_cost
from core.critic_rules import CriticEvaluation, CriticRule, TriggeredFlaw, evaluate_critic
from core.materials import Material, PartSpec, get_material_by_name
from core.physics import PhysicsResult, evaluate_physics
from core.reliability import ReliabilityResult, evaluate_reliability


@dataclass(frozen=True)
class MitigationState:
    """Tracks applied mitigations, added cost, and active joining method for a material."""

    applied_rule_ids: Set[str]
    extra_cost_inr: float = 0.0
    join_method: str = config.DEFAULT_JOIN_METHOD
    notes: List[str] | None = None


@dataclass(frozen=True)
class CandidateEvaluation:
    """Complete deterministic evaluation for one candidate material."""

    material: Material
    physics: PhysicsResult
    cost: CostBreakdown
    reliability: ReliabilityResult
    critic: CriticEvaluation
    norm_mass: float
    norm_cost: float
    norm_joining_repair: float
    weighted_utility: float
    final_score: float
    status: str  # "eligible" or "rejected"
    rejection_reason: str
    join_method: str
    applied_mitigations: tuple[str, ...]
    p_best: float = 0.0
    is_pareto: bool = False


def normalize_weights(weights: Mapping[str, float]) -> Dict[str, float]:
    """Normalize (weight, cost, joining_repair) weights to sum to 1.0."""
    keys = ("weight", "cost", "joining_repair")
    raw = {k: max(0.0, float(weights.get(k, 0.0))) for k in keys}
    total = sum(raw.values())
    if total <= config.EPSILON:
        return {k: 1.0 / len(keys) for k in keys}
    return {k: v / total for k, v in raw.items()}


def min_max_normalize_lower_is_better(values: Sequence[float]) -> List[float]:
    """Min-max normalize values so lower raw cost/mass/risk maps to higher score in [0, 1].

    Formula:
        n_j = (max(x) - x_j) / (max(x) - min(x))
    If all values are identical (max == min), returns 1.0 for every candidate.
    """
    if not values:
        return []
    arr = np.asarray(values, dtype=float)
    v_min = float(np.min(arr))
    v_max = float(np.max(arr))
    span = v_max - v_min
    if span <= config.EPSILON:
        return [1.0 for _ in values]
    return [float((v_max - x) / span) for x in arr]


def compute_final_score(
    reliability: float,
    survival: float,
    weights: Mapping[str, float],
    norm_mass: float,
    norm_cost: float,
    norm_joining_repair: float,
) -> Tuple[float, float]:
    """Compute weighted utility and final composite score.

    Formula:
        U_j     = sum_i (w_i * n_ij)
        Score_j = Rel_j * Surv_j * U_j
    """
    w = normalize_weights(weights)
    utility = (
        w["weight"] * norm_mass
        + w["cost"] * norm_cost
        + w["joining_repair"] * norm_joining_repair
    )
    score = float(reliability * survival * utility)
    return float(utility), score


def compute_pareto_front(masses: Sequence[float], costs: Sequence[float]) -> List[bool]:
    """Identify the non-dominated Pareto front minimizing (mass, cost)."""
    n = len(masses)
    is_pareto = [True] * n
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            no_worse = masses[j] <= masses[i] and costs[j] <= costs[i]
            strictly_better = masses[j] < masses[i] or costs[j] < costs[i]
            if no_worse and strictly_better:
                is_pareto[i] = False
                break
    return is_pareto


def evaluate_all_candidates(
    materials: List[Material],
    spec: PartSpec,
    rules: List[CriticRule],
    weights: Mapping[str, float],
    mitigations: Optional[Dict[str, MitigationState]] = None,
    use_critic: bool = True,
    mc_samples: int = config.DEFAULT_MC_RUNS,
    seed: Optional[int] = config.DEFAULT_SEED,
) -> List[CandidateEvaluation]:
    """Run physics, cost, reliability, critic, normalization, and scoring for all candidates.

    Args:
        materials: List of Material candidates.
        spec: Part specification including constraints and joined-to material.
        rules: Loaded critic flaw rules.
        weights: Dict with keys 'weight', 'cost', 'joining_repair'.
        mitigations: Optional per-material MitigationState dict applied during battle rounds.
        use_critic: If False (single-agent baseline), sets Surv = 1.0 and skips critic penalties.
        mc_samples: Sample count for per-candidate Monte Carlo Pf estimation.
        seed: Random seed for reproducible reliability MC sampling.

    Returns:
        List of CandidateEvaluation sorted with eligible candidates first by descending
        final_score, then rejected candidates by descending final_score.
    """
    joined_mat = get_material_by_name(materials, spec.joined_to)
    mit_map = mitigations if mitigations is not None else {}

    prelim: List[tuple[Material, PhysicsResult, CostBreakdown, ReliabilityResult, CriticEvaluation, MitigationState]] = []
    for idx, mat in enumerate(materials):
        m_state = mit_map.get(mat.name, MitigationState(applied_rule_ids=set()))
        phys = evaluate_physics(mat, spec)
        cost = compute_total_cost(
            material=mat,
            mass_kg=phys.mass_kg,
            annual_volume=spec.annual_volume,
            extra_mitigation_cost_inr=m_state.extra_cost_inr,
        )
        rel = evaluate_reliability(
            material=mat,
            sigma_applied_MPa=phys.sigma_applied_MPa,
            load_cov=config.LOAD_COV,
            n_samples=mc_samples,
            seed=(seed + idx) if seed is not None else None,
        )
        if use_critic:
            critic_eval = evaluate_critic(
                material=mat,
                joined_to_material=joined_mat,
                rules=rules,
                mass_kg=phys.mass_kg,
                total_cost_inr=cost.total_cost_inr,
                repair_cost_inr=cost.repair_cost_full_inr,
                applied_mitigations=m_state.applied_rule_ids,
            )
        else:
            critic_eval = CriticEvaluation(
                galvanic_diff_V=abs(mat.galvanic_potential_V - joined_mat.galvanic_potential_V),
                p_galvanic=0.0,
                flaws=[],
                survival=1.0,
            )
        prelim.append((mat, phys, cost, rel, critic_eval, m_state))

    masses = [p[1].mass_kg for p in prelim]
    costs = [p[2].total_cost_inr for p in prelim]
    jr_burdens = [p[2].joining_repair_burden_inr for p in prelim]

    norm_masses = min_max_normalize_lower_is_better(masses)
    norm_costs = min_max_normalize_lower_is_better(costs)
    norm_jrs = min_max_normalize_lower_is_better(jr_burdens)
    pareto_flags = compute_pareto_front(masses, costs)

    evaluations: List[CandidateEvaluation] = []
    for i, (mat, phys, cost, rel, critic_eval, m_state) in enumerate(prelim):
        utility, score = compute_final_score(
            reliability=rel.reliability,
            survival=critic_eval.survival,
            weights=weights,
            norm_mass=norm_masses[i],
            norm_cost=norm_costs[i],
            norm_joining_repair=norm_jrs[i],
        )

        reasons: List[str] = []
        if phys.mass_kg > spec.max_mass_kg:
            reasons.append(f"Mass {phys.mass_kg:.1f} kg > max {spec.max_mass_kg:.1f} kg")
        if cost.total_cost_inr > spec.max_cost_inr:
            reasons.append(
                f"Cost INR {cost.total_cost_inr:,.0f} > max INR {spec.max_cost_inr:,.0f}"
            )
        status = "rejected" if reasons else "eligible"
        rejection_reason = "; ".join(reasons)

        evaluations.append(
            CandidateEvaluation(
                material=mat,
                physics=phys,
                cost=cost,
                reliability=rel,
                critic=critic_eval,
                norm_mass=norm_masses[i],
                norm_cost=norm_costs[i],
                norm_joining_repair=norm_jrs[i],
                weighted_utility=utility,
                final_score=score,
                status=status,
                rejection_reason=rejection_reason,
                join_method=m_state.join_method,
                applied_mitigations=tuple(sorted(m_state.applied_rule_ids)),
                is_pareto=pareto_flags[i],
            )
        )

    evaluations.sort(
        key=lambda e: (1 if e.status == "eligible" else 0, e.final_score),
        reverse=True,
    )
    return evaluations


def evaluations_to_dataframe(evaluations: List[CandidateEvaluation]) -> pd.DataFrame:
    """Convert candidate evaluations into a display/export pandas DataFrame."""
    rows = []
    for rank, ev in enumerate(evaluations, start=1):
        beta_disp = "inf" if np.isinf(ev.reliability.beta) else round(ev.reliability.beta, 2)
        verdict = (
            "Recommended"
            if rank == 1 and ev.status == "eligible"
            else ("Eligible" if ev.status == "eligible" else "Rejected")
        )
        rows.append(
            {
                "Rank": rank,
                "Material": ev.material.name,
                "Status": ev.status,
                "Verdict": verdict,
                "Thickness (mm)": round(ev.physics.thickness_m * 1000.0, 2),
                "Mass (kg)": round(ev.physics.mass_kg, 2),
                "Ashby (rho/E^1/3)": round(ev.physics.ashby_index, 1),
                "Total Cost (INR)": round(ev.cost.total_cost_inr, 0),
                "Stress (MPa)": round(ev.physics.sigma_applied_MPa, 1),
                "Beta": beta_disp,
                "Pf (Analytical)": ev.reliability.pf_analytical,
                "Pf (MC)": ev.reliability.pf_mc,
                "Rel": round(ev.reliability.reliability, 4),
                "Surv": round(ev.critic.survival, 4),
                "Final Score": round(ev.final_score, 4),
                "P(best)": round(ev.p_best, 4),
                "Pareto": ev.is_pareto,
                "Join Method": ev.join_method,
                "Main Risk": ev.critic.main_risk,
                "Rejection Reason": ev.rejection_reason,
            }
        )
    return pd.DataFrame(rows)
