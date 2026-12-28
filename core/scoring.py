"""Normalization, constraint checking, and composite scoring for MatDuel.

Formulas:
- Min-max normalization across candidates so HIGHER is always better:
    For cost-like metrics (mass, cost, repair_cost_factor):
        n_ij = (max_j - x_ij) / (max_j - min_j)
    If max_j == min_j, returns 1.0 for all candidates.
- Final score:
    Score_j = Rel_j * Surv_j * (w_weight * n_mass + w_cost * n_cost + w_repair * n_repair)
- Candidates exceeding max_mass_kg or max_cost_inr are marked ``rejected``
  with a plain-language reason and excluded from winning.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Set

from core.cost import CostBreakdown, compute_cost_breakdown
from core.critic_rules import CriticRule, TriggeredFlaw, evaluate_flaws
from core.materials import Material
from core.physics import PhysicsResult, evaluate_physics
from core.reliability import ReliabilityResult, evaluate_reliability


@dataclass(frozen=True)
class PartSpec:
    """User-supplied engineering requirements and scoring weights."""

    part_type: str
    b_m: float
    L_m: float
    stiffness_N_m: float
    load_F_N: float
    max_mass_kg: float
    max_cost_inr: float
    annual_volume: int
    joined_to: str
    w_weight: float
    w_cost: float
    w_repair: float


@dataclass
class CandidateEvaluation:
    """Full deterministic evaluation record for one material candidate."""

    material: Material
    physics: PhysicsResult
    cost: CostBreakdown
    reliability: ReliabilityResult
    flaws: List[TriggeredFlaw]
    surv: float
    n_mass: float = 0.0
    n_cost: float = 0.0
    n_repair: float = 0.0
    utility: float = 0.0
    score: float = 0.0
    p_best: float = 0.0
    rejected: bool = False
    rejection_reasons: List[str] = field(default_factory=list)
    applied_mitigations: List[str] = field(default_factory=list)
    main_risk: str = "None"
    verdict: str = "Candidate"
    is_pareto: bool = False


def normalize_weights(w_weight: float, w_cost: float, w_repair: float) -> tuple[float, float, float]:
    """Normalize three non-negative weights so they sum to 1.0."""
    total = max(w_weight, 0.0) + max(w_cost, 0.0) + max(w_repair, 0.0)
    if total <= 0.0:
        return (1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0)
    return (max(w_weight, 0.0) / total, max(w_cost, 0.0) / total, max(w_repair, 0.0) / total)


def min_max_normalize_lower_better(values: List[float]) -> List[float]:
    """Min-max normalize a list of lower-is-better values to [0, 1] higher-is-better."""
    if not values:
        return []
    lo = min(values)
    hi = max(values)
    if hi - lo <= 1e-12:
        return [1.0 for _ in values]
    return [(hi - v) / (hi - lo) for v in values]


def compute_pareto_front(evals: List[CandidateEvaluation]) -> None:
    """Flag non-dominated candidates on (mass_kg, total_cost_inr) in-place."""
    for i, a in enumerate(evals):
        dominated = False
        for j, b in enumerate(evals):
            if i == j:
                continue
            no_worse = b.physics.mass_kg <= a.physics.mass_kg and b.cost.total_cost_inr <= a.cost.total_cost_inr
            strictly_better = b.physics.mass_kg < a.physics.mass_kg or b.cost.total_cost_inr < a.cost.total_cost_inr
            if no_worse and strictly_better:
                dominated = True
                break
        a.is_pareto = not dominated


def evaluate_all_candidates(
    materials: List[Material],
    joined_to: Material,
    rules: List[CriticRule],
    spec: PartSpec,
    mitigations_by_material: Dict[str, Set[str]] | None = None,
    use_critic: bool = True,
    n_mc_samples: int = 2000,
    seed: int = 42,
) -> List[CandidateEvaluation]:
    """Run the full deterministic evaluation pipeline across all candidates.

    Args:
        use_critic: When False (single-agent baseline), Surv is set to 1.0 and
            flaw penalties are excluded from the score.
    """
    mit_map = mitigations_by_material or {}
    w_w, w_c, w_r = normalize_weights(spec.w_weight, spec.w_cost, spec.w_repair)
    results: List[CandidateEvaluation] = []

    for idx, mat in enumerate(materials):
        applied = mit_map.get(mat.name, set())
        phys = evaluate_physics(
            density_kg_m3=mat.density_kg_m3,
            E_GPa=mat.E_GPa,
            width_m=spec.b_m,
            length_m=spec.L_m,
            stiffness_N_m=spec.stiffness_N_m,
            load_F_N=spec.load_F_N,
        )
        flaws, surv = evaluate_flaws(mat, joined_to, rules, applied)

        extra_cost = sum(f.mitigation_cost_inr for f in flaws if f.mitigated)
        cost = compute_cost_breakdown(
            material_name=mat.name,
            mass_kg=phys.mass_kg,
            price_inr_per_kg=mat.price_inr_per_kg,
            scrap_fraction=mat.scrap_fraction,
            repair_cost_factor=mat.repair_cost_factor,
            p_damage=mat.p_damage,
            annual_volume=spec.annual_volume,
            extra_mitigation_cost_inr=extra_cost,
        )
        rel = evaluate_reliability(
            yield_MPa=mat.yield_MPa,
            yield_cov=mat.yield_cov,
            weld_knockdown=mat.weld_knockdown,
            weld_cov=mat.weld_cov,
            sigma_applied_MPa=phys.sigma_applied_MPa,
            n_mc_samples=n_mc_samples,
            seed=seed + idx * 17,
        )

        reasons: List[str] = []
        if phys.mass_kg > spec.max_mass_kg:
            reasons.append(
                f"Exceeds max mass ({phys.mass_kg:.1f} kg > {spec.max_mass_kg:.1f} kg)"
            )
        if cost.total_cost_inr > spec.max_cost_inr:
            reasons.append(
                f"Exceeds max cost (INR {cost.total_cost_inr:,.0f} > INR {spec.max_cost_inr:,.0f})"
            )

        unmitigated = [f for f in flaws if not f.mitigated]
        if unmitigated:
            top_flaw = max(unmitigated, key=lambda f: f.effective_p_k)
            main_risk = f"{top_flaw.title} (p={top_flaw.effective_p_k:.2f})"
        elif flaws:
            top_flaw = max(flaws, key=lambda f: f.effective_p_k)
            main_risk = f"{top_flaw.title} [mitigated] (p={top_flaw.effective_p_k:.2f})"
        else:
            main_risk = "No active flaw triggered"

        effective_surv = surv if use_critic else 1.0
        results.append(
            CandidateEvaluation(
                material=mat,
                physics=phys,
                cost=cost,
                reliability=rel,
                flaws=flaws,
                surv=effective_surv,
                rejected=len(reasons) > 0,
                rejection_reasons=reasons,
                applied_mitigations=[f.mitigation_name for f in flaws if f.mitigated],
                main_risk=main_risk,
            )
        )

    # Min-max normalize across all candidates so higher is better
    n_masses = min_max_normalize_lower_better([r.physics.mass_kg for r in results])
    n_costs = min_max_normalize_lower_better([r.cost.total_cost_inr for r in results])
    n_repairs = min_max_normalize_lower_better([r.material.repair_cost_factor for r in results])

    for i, r in enumerate(results):
        r.n_mass = n_masses[i]
        r.n_cost = n_costs[i]
        r.n_repair = n_repairs[i]
        r.utility = w_w * r.n_mass + w_c * r.n_cost + w_r * r.n_repair
        r.score = r.reliability.reliability * r.surv * r.utility

    compute_pareto_front(results)

    # Sort: feasible candidates first (descending score), then rejected (descending score)
    results.sort(key=lambda r: (r.rejected, -r.score))

    for rank_idx, r in enumerate(results):
        if r.rejected:
            r.verdict = "Rejected"
        elif rank_idx == 0:
            r.verdict = "Recommended"
        else:
            r.verdict = "Runner-up"

    return results
