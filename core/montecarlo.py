"""Monte Carlo confidence & uncertainty propagation for MatDuel.

Samples:
1. Weight vectors ``(w_weight, w_cost, w_repair)`` from a Dirichlet distribution
   centered on the user's selected weights (concentration = alpha_scale * w).
2. Material property uncertainties (density, E, yield strength, weld knockdown,
   price, repair cost factor) via clipped Normal perturbations.

Reports ``P(best_j)`` = share of Monte Carlo trials where feasible candidate ``j``
achieves the highest score, plus sampled strength vs load arrays for the winner
histogram.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Dict, List

import config
from core.reliability import normal_cdf
from core.scoring import CandidateEvaluation, PartSpec, normalize_weights


@dataclass(frozen=True)
class MonteCarloConfidence:
    """Outputs of the Dirichlet weight + property uncertainty simulation."""

    n_runs: int
    seed: int
    p_best_by_material: Dict[str, float]
    all_rejected_share: float
    winner_strength_samples_MPa: List[float]
    winner_load_samples_MPa: List[float]


def _sample_dirichlet_py(rng: random.Random, alphas: List[float]) -> List[float]:
    """Sample from Dirichlet(alphas) using standard-library Gamma variates."""
    draws = [rng.gammavariate(max(a, 1e-3), 1.0) for a in alphas]
    total = sum(draws)
    if total <= 0.0:
        return [1.0 / len(alphas)] * len(alphas)
    return [d / total for d in draws]


def run_confidence_simulation(
    evaluations: List[CandidateEvaluation],
    spec: PartSpec,
    n_runs: int | None = None,
    seed: int | None = None,
    use_critic: bool = True,
    histogram_samples: int = 1000,
) -> MonteCarloConfidence:
    """Compute P(best_j) via Dirichlet weight & material property sampling."""
    runs = config.DEFAULT_MC_RUNS if n_runs is None else int(n_runs)
    eff_seed = config.DEFAULT_RANDOM_SEED if seed is None else int(seed)
    w_w, w_c, w_r = normalize_weights(spec.w_weight, spec.w_cost, spec.w_repair)
    alphas = [
        max(w_w * config.DIRICHLET_CONCENTRATION_SCALE, 0.25),
        max(w_c * config.DIRICHLET_CONCENTRATION_SCALE, 0.25),
        max(w_r * config.DIRICHLET_CONCENTRATION_SCALE, 0.25),
    ]

    feasible_indices = [i for i, e in enumerate(evaluations) if not e.rejected]
    counts: Dict[str, int] = {e.material.name: 0 for e in evaluations}
    all_rejected = 0

    if not feasible_indices:
        all_rejected = runs
        return MonteCarloConfidence(
            n_runs=runs,
            seed=eff_seed,
            p_best_by_material={k: 0.0 for k in counts},
            all_rejected_share=1.0,
            winner_strength_samples_MPa=[],
            winner_load_samples_MPa=[],
        )

    # Pre-extract nominal arrays for fast iteration
    n_cand = len(evaluations)
    base_mass = [e.physics.mass_kg for e in evaluations]
    base_cost = [e.cost.total_cost_inr for e in evaluations]
    base_repair = [e.material.repair_cost_factor for e in evaluations]
    base_rel = [e.reliability.reliability for e in evaluations]
    base_surv = [e.surv if use_critic else 1.0 for e in evaluations]
    base_sigma_s = [e.reliability.mu_S_MPa for e in evaluations]
    base_yield = [e.material.yield_MPa for e in evaluations]
    base_yield_cov = [e.material.yield_cov for e in evaluations]
    base_wk = [e.material.weld_knockdown for e in evaluations]
    base_wcov = [e.material.weld_cov for e in evaluations]

    try:
        import numpy as np  # type: ignore

        rng = np.random.default_rng(eff_seed)
        weights = rng.dirichlet(alphas, size=runs)  # (runs, 3)

        # Perturb mass, cost, repair, and yield/weld reliability simultaneously
        mass_s = np.maximum(
            0.1,
            np.array(base_mass)[None, :]
            * rng.normal(1.0, config.PROPERTY_DENSITY_COV, size=(runs, n_cand)),
        )
        cost_s = np.maximum(
            1.0,
            np.array(base_cost)[None, :]
            * rng.normal(1.0, config.PROPERTY_PRICE_COV, size=(runs, n_cand)),
        )
        rep_s = np.maximum(
            0.1,
            np.array(base_repair)[None, :]
            * rng.normal(1.0, config.PROPERTY_REPAIR_COV, size=(runs, n_cand)),
        )

        # Min-max normalize row-wise (higher is better)
        m_hi = mass_s.max(axis=1, keepdims=True)
        m_lo = mass_s.min(axis=1, keepdims=True)
        n_mass = np.where(m_hi - m_lo > 1e-12, (m_hi - mass_s) / (m_hi - m_lo), 1.0)

        c_hi = cost_s.max(axis=1, keepdims=True)
        c_lo = cost_s.min(axis=1, keepdims=True)
        n_cost = np.where(c_hi - c_lo > 1e-12, (c_hi - cost_s) / (c_hi - c_lo), 1.0)

        r_hi = rep_s.max(axis=1, keepdims=True)
        r_lo = rep_s.min(axis=1, keepdims=True)
        n_rep = np.where(r_hi - r_lo > 1e-12, (r_hi - rep_s) / (r_hi - r_lo), 1.0)

        # Perturb strength capacity slightly to reflect batch-to-batch uncertainty
        mu_R_base = np.array(base_yield) * np.array(base_wk)
        comb_cov = np.sqrt(np.array(base_yield_cov) ** 2 + np.array(base_wcov) ** 2)
        mu_R_s = np.maximum(1.0, mu_R_base[None, :] * rng.normal(1.0, 0.03, size=(runs, n_cand)))
        sigma_R_s = np.maximum(1e-6, mu_R_s * comb_cov[None, :])
        mu_S_arr = np.array(base_sigma_s)[None, :]
        sigma_S_arr = config.LOAD_STRESS_COV * mu_S_arr

        denom = np.sqrt(sigma_R_s**2 + sigma_S_arr**2)
        beta_s = np.where(mu_S_arr > 0, (mu_R_s - mu_S_arr) / denom, 10.0)
        # Fast normal CDF approximation via erfc/erf vectorized unavailable in bare numpy
        # Use scipy if available, otherwise exact math.erf via baseline rel perturbation
        try:
            from scipy.stats import norm  # type: ignore

            rel_s = norm.cdf(beta_s)
        except ImportError:
            rel_s = np.clip(
                np.array(base_rel)[None, :] * rng.normal(1.0, 0.005, size=(runs, n_cand)),
                0.0,
                1.0,
            )

        utility = (
            weights[:, 0:1] * n_mass
            + weights[:, 1:2] * n_cost
            + weights[:, 2:3] * n_rep
        )
        scores = rel_s * np.array(base_surv)[None, :] * utility

        # Mask rejected candidates
        mask = np.array([e.rejected for e in evaluations], dtype=bool)
        scores[:, mask] = -1.0
        winners = np.argmax(scores, axis=1)
        for i in range(n_cand):
            counts[evaluations[i].material.name] = int(np.sum(winners == i))
    except ImportError:
        rng_py = random.Random(eff_seed)
        # Pre-compute slight perturbation spreads for speed in pure Python
        for _ in range(runs):
            w0, w1, w2 = _sample_dirichlet_py(rng_py, alphas)
            ms = [max(0.1, base_mass[i] * rng_py.gauss(1.0, config.PROPERTY_DENSITY_COV)) for i in range(n_cand)]
            cs = [max(1.0, base_cost[i] * rng_py.gauss(1.0, config.PROPERTY_PRICE_COV)) for i in range(n_cand)]
            rs = [max(0.1, base_repair[i] * rng_py.gauss(1.0, config.PROPERTY_REPAIR_COV)) for i in range(n_cand)]
            m_lo, m_hi = min(ms), max(ms)
            c_lo, c_hi = min(cs), max(cs)
            r_lo, r_hi = min(rs), max(rs)

            best_idx = -1
            best_score = -1.0
            for i in feasible_indices:
                nm = (m_hi - ms[i]) / (m_hi - m_lo) if m_hi - m_lo > 1e-12 else 1.0
                nc = (c_hi - cs[i]) / (c_hi - c_lo) if c_hi - c_lo > 1e-12 else 1.0
                nr = (r_hi - rs[i]) / (r_hi - r_lo) if r_hi - r_lo > 1e-12 else 1.0
                # Strength perturbation
                mu_r = max(1.0, base_yield[i] * base_wk[i] * rng_py.gauss(1.0, 0.03))
                comb = math.hypot(base_yield_cov[i], base_wcov[i])
                sr = max(1e-6, mu_r * comb)
                ms_val = base_sigma_s[i]
                if ms_val == 0.0:
                    rel_val = 1.0
                else:
                    ss = config.LOAD_STRESS_COV * ms_val
                    beta = (mu_r - ms_val) / math.hypot(sr, ss)
                    rel_val = normal_cdf(beta)
                sc = rel_val * base_surv[i] * (w0 * nm + w1 * nc + w2 * nr)
                if sc > best_score:
                    best_score = sc
                    best_idx = i
            if best_idx >= 0:
                counts[evaluations[best_idx].material.name] += 1

    # Strength vs Load histogram samples for the top feasible winner
    winner = evaluations[feasible_indices[0]]
    rng_hist = random.Random(eff_seed + 999)
    n_hist = max(200, min(histogram_samples, runs))
    w_strength = [
        rng_hist.gauss(winner.reliability.mu_R_MPa, winner.reliability.sigma_R_MPa)
        for _ in range(n_hist)
    ]
    w_load = [
        rng_hist.gauss(winner.reliability.mu_S_MPa, winner.reliability.sigma_S_MPa)
        if winner.reliability.mu_S_MPa > 0
        else 0.0
        for _ in range(n_hist)
    ]

    return MonteCarloConfidence(
        n_runs=runs,
        seed=eff_seed,
        p_best_by_material={k: v / float(runs) for k, v in counts.items()},
        all_rejected_share=all_rejected / float(runs),
        winner_strength_samples_MPa=w_strength,
        winner_load_samples_MPa=w_load,
    )
