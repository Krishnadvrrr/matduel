"""Vectorized Dirichlet-weight and material-uncertainty Monte Carlo ranking engine."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Dict, List, Mapping, Optional

import numpy as np
from scipy.stats import norm

import config
from core.cost import get_process_cost_params
from core.critic_rules import CriticRule, evaluate_critic
from core.materials import Material, PartSpec, get_material_by_name
from core.physics import vectorized_physics
from core.scoring import CandidateEvaluation, MitigationState, normalize_weights


@dataclass(frozen=True)
class MonteCarloRankingResult:
    """Output of Monte Carlo weight + material property uncertainty ranking."""

    n_runs: int
    p_best: Dict[str, float]
    win_counts: Dict[str, int]
    mean_scores: Dict[str, float]
    eligible_only_mode: bool


def _vec_min_max_lower_better(matrix: np.ndarray) -> np.ndarray:
    """Min-max normalize each row (shape: [n_runs, n_mats]) so lower is better."""
    row_min = np.min(matrix, axis=1, keepdims=True)
    row_max = np.max(matrix, axis=1, keepdims=True)
    span = row_max - row_min
    out = np.ones_like(matrix)
    mask = span[:, 0] > config.EPSILON
    out[mask] = (row_max[mask] - matrix[mask]) / span[mask]
    return out


def run_ranking_monte_carlo(
    materials: List[Material],
    spec: PartSpec,
    rules: List[CriticRule],
    weights: Mapping[str, float],
    n_runs: int = config.DEFAULT_MC_RUNS,
    seed: Optional[int] = config.DEFAULT_SEED,
    mitigations: Optional[Dict[str, MitigationState]] = None,
    use_critic: bool = True,
    concentration: float = config.DIRICHLET_CONCENTRATION,
    property_covs: Optional[Dict[str, float]] = None,
) -> MonteCarloRankingResult:
    """Compute P(best_j) by sampling Dirichlet weights and material property uncertainty.

    Each of the `n_runs` trials:
      1. Draws weights (w_weight, w_cost, w_join_repair) ~ Dirichlet(alpha) where
         alpha_i = max(base_w_i * concentration, DIRICHLET_ALPHA_FLOOR).
      2. Perturbs material density, E, yield strength, price, and weld knockdown
         using clipped Normal multipliers with COVs from CSV / config.
      3. Recomputes thickness, mass, cost, applied stress, analytical beta/Rel,
         row-wise min-max normalization, and Score_j = Rel_j * Surv_j * sum(w_i * n_ij).
      4. Checks max mass / max cost feasibility and awards the win to the highest
         scoring eligible candidate (falls back to all candidates if none eligible).
    """
    if n_runs <= 0:
        raise ValueError("n_runs must be strictly positive.")
    if not materials:
        return MonteCarloRankingResult(0, {}, {}, {}, True)

    rng = np.random.default_rng(seed)
    n_mats = len(materials)
    w_norm = normalize_weights(weights)
    w_vec = np.array([w_norm["weight"], w_norm["cost"], w_norm["joining_repair"]], dtype=float)
    alpha = np.maximum(w_vec * concentration, config.DIRICHLET_ALPHA_FLOOR)
    sampled_weights = rng.dirichlet(alpha, size=n_runs)  # [n_runs, 3]

    covs = property_covs if property_covs is not None else config.PROPERTY_MC_COVS
    joined_mat = get_material_by_name(materials, spec.joined_to)
    mit_map = mitigations if mitigations is not None else {}

    masses = np.empty((n_runs, n_mats), dtype=float)
    costs = np.empty((n_runs, n_mats), dtype=float)
    jr_burdens = np.empty((n_runs, n_mats), dtype=float)
    reliabilities = np.empty((n_runs, n_mats), dtype=float)
    survivals = np.empty(n_mats, dtype=float)

    effective_volume = max(int(spec.annual_volume), 1)
    for j, mat in enumerate(materials):
        m_state = mit_map.get(mat.name, MitigationState(applied_rule_ids=set()))
        cost_params = get_process_cost_params(mat.name)
        process_total = float(cost_params["process_unit_inr"] + cost_params["tooling_inr"] / effective_volume)
        join_cost = float(cost_params["join_inr"])
        repair_full = float(config.BASE_REPAIR_COST_INR * mat.repair_cost_factor)
        expected_repair = float(mat.p_damage * repair_full)
        fixed_jr = join_cost + expected_repair + float(m_state.extra_cost_inr)

        # Sample correlated-free property perturbations around nominal values
        rho_s = mat.density_kg_m3 * np.clip(
            rng.normal(1.0, covs.get("density_kg_m3", 0.0), size=n_runs), 0.70, 1.30
        )
        E_s = mat.E_GPa * np.clip(
            rng.normal(1.0, covs.get("E_GPa", 0.0), size=n_runs), 0.60, 1.40
        )
        price_s = mat.price_inr_per_kg * np.clip(
            rng.normal(1.0, covs.get("price_inr_per_kg", 0.0), size=n_runs), 0.50, 1.60
        )
        yield_s = mat.yield_MPa * np.clip(
            rng.normal(1.0, mat.yield_cov, size=n_runs), 0.40, 1.60
        )
        wk_s = mat.weld_knockdown * np.clip(
            rng.normal(1.0, mat.weld_cov, size=n_runs), 0.40, 1.40
        )
        wk_s = np.clip(wk_s, 0.10, 1.0)

        _, mass_s, sigma_s = vectorized_physics(rho_s, E_s, spec)
        mat_cost_s = mass_s * price_s * (1.0 + mat.scrap_fraction)
        total_cost_s = mat_cost_s + process_total + fixed_jr

        if spec.load_n == 0.0:
            rel_s = np.ones(n_runs, dtype=float)
        else:
            mu_R_s = yield_s * wk_s
            cov_R = float(np.sqrt(mat.yield_cov**2 + mat.weld_cov**2))
            sigma_R_s = mu_R_s * cov_R
            sigma_S_s = config.LOAD_COV * sigma_s
            denom = np.sqrt(sigma_R_s**2 + sigma_S_s**2)
            beta_s = (mu_R_s - sigma_s) / np.maximum(denom, config.EPSILON)
            rel_s = 1.0 - norm.cdf(-beta_s)

        if use_critic:
            # Survival depends primarily on discrete rules & galvanic potential
            nom_critic = evaluate_critic(
                material=mat,
                joined_to_material=joined_mat,
                rules=rules,
                mass_kg=float(np.mean(mass_s)),
                total_cost_inr=float(np.mean(total_cost_s)),
                repair_cost_inr=repair_full,
                applied_mitigations=m_state.applied_rule_ids,
            )
            survivals[j] = nom_critic.survival
        else:
            survivals[j] = 1.0

        masses[:, j] = mass_s
        costs[:, j] = total_cost_s
        jr_burdens[:, j] = fixed_jr
        reliabilities[:, j] = rel_s

    n_mass = _vec_min_max_lower_better(masses)
    n_cost = _vec_min_max_lower_better(costs)
    n_jr = _vec_min_max_lower_better(jr_burdens)

    w_w = sampled_weights[:, 0:1]
    w_c = sampled_weights[:, 1:2]
    w_j = sampled_weights[:, 2:3]
    utility = w_w * n_mass + w_c * n_cost + w_j * n_jr
    scores = reliabilities * survivals[np.newaxis, :] * utility

    feasible = (masses <= spec.max_mass_kg) & (costs <= spec.max_cost_inr)
    any_feasible = np.any(feasible, axis=1)
    eligible_only_mode = bool(np.mean(any_feasible) >= 0.5)

    masked_scores = np.where(feasible, scores, -1.0)
    fallback_winners = np.argmax(scores, axis=1)
    feasible_winners = np.argmax(masked_scores, axis=1)
    winners = np.where(any_feasible, feasible_winners, fallback_winners)

    counts_arr = np.bincount(winners, minlength=n_mats)
    win_counts = {materials[j].name: int(counts_arr[j]) for j in range(n_mats)}
    p_best = {materials[j].name: float(counts_arr[j] / n_runs) for j in range(n_mats)}
    mean_scores = {materials[j].name: float(np.mean(scores[:, j])) for j in range(n_mats)}

    return MonteCarloRankingResult(
        n_runs=n_runs,
        p_best=p_best,
        win_counts=win_counts,
        mean_scores=mean_scores,
        eligible_only_mode=eligible_only_mode,
    )


def attach_p_best(
    evaluations: List[CandidateEvaluation],
    mc_result: MonteCarloRankingResult,
) -> List[CandidateEvaluation]:
    """Attach Monte Carlo P(best) values to CandidateEvaluation objects."""
    return [
        replace(ev, p_best=mc_result.p_best.get(ev.material.name, 0.0))
        for ev in evaluations
    ]
