"""Analytical (Cornell/FORM) and Monte Carlo structural reliability calculations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np
from scipy.stats import norm

import config
from core.materials import Material


@dataclass(frozen=True)
class ReliabilityResult:
    """Strength-vs-load reliability metrics (both analytical and Monte Carlo)."""

    mu_R_MPa: float
    sigma_R_MPa: float
    mu_S_MPa: float
    sigma_S_MPa: float
    combined_cov_R: float
    beta: float
    pf_analytical: float
    reliability: float
    pf_mc: float
    reliability_mc: float
    mc_samples: int


def combined_strength_cov(yield_cov: float, weld_cov: float) -> float:
    """Combine independent material yield and weld-knockdown COVs in quadrature.

    Formula:
        COV_R = sqrt(yield_cov^2 + weld_cov^2)
    """
    if yield_cov < 0 or weld_cov < 0:
        raise ValueError("COVs must be non-negative.")
    return float(np.sqrt(yield_cov**2 + weld_cov**2))


def analytical_reliability(
    mu_R_MPa: float,
    sigma_R_MPa: float,
    mu_S_MPa: float,
    sigma_S_MPa: float,
) -> Tuple[float, float, float]:
    """Compute Cornell reliability index beta, failure probability Pf, and Rel = 1 - Pf.

    Formulas (independent Normal strength R and load stress S):
        beta = (mu_R - mu_S) / sqrt(sigma_R^2 + sigma_S^2)
        Pf   = Phi(-beta)
        Rel  = 1 - Pf

    Edge cases:
        - If sigma_R == 0 and sigma_S == 0: deterministic comparison (beta = +/-inf).
    """
    denom = float(np.sqrt(sigma_R_MPa**2 + sigma_S_MPa**2))
    margin = mu_R_MPa - mu_S_MPa
    if denom <= config.EPSILON:
        if margin > 0:
            return float("inf"), 0.0, 1.0
        if margin < 0:
            return float("-inf"), 1.0, 0.0
        return 0.0, 0.5, 0.5

    beta = float(margin / denom)
    pf = float(norm.cdf(-beta))
    rel = float(1.0 - pf)
    return beta, pf, rel


def monte_carlo_failure_probability(
    mu_R_MPa: float,
    sigma_R_MPa: float,
    mu_S_MPa: float,
    sigma_S_MPa: float,
    n_samples: int = config.DEFAULT_MC_RUNS,
    seed: Optional[int] = config.DEFAULT_SEED,
    return_samples: bool = False,
) -> Tuple[float, Optional[np.ndarray], Optional[np.ndarray]]:
    """Estimate failure probability P(R <= S) via direct Normal Monte Carlo sampling."""
    if n_samples <= 0:
        raise ValueError("n_samples must be positive.")

    rng = np.random.default_rng(seed)
    R = rng.normal(loc=mu_R_MPa, scale=max(sigma_R_MPa, 0.0), size=n_samples)
    S = rng.normal(loc=mu_S_MPa, scale=max(sigma_S_MPa, 0.0), size=n_samples)
    pf_mc = float(np.mean(R <= S))
    if return_samples:
        return pf_mc, R, S
    return pf_mc, None, None


def evaluate_reliability(
    material: Material,
    sigma_applied_MPa: float,
    load_cov: float = config.LOAD_COV,
    n_samples: int = config.DEFAULT_MC_RUNS,
    seed: Optional[int] = config.DEFAULT_SEED,
) -> ReliabilityResult:
    """Evaluate analytical and Monte Carlo reliability for a joined material zone.

    Formulas:
        mu_R    = yield_MPa * weld_knockdown
        COV_R   = sqrt(yield_cov^2 + weld_cov^2)
        sigma_R = mu_R * COV_R
        mu_S    = sigma_applied_MPa
        sigma_S = load_cov * sigma_applied_MPa
    """
    if sigma_applied_MPa < 0:
        raise ValueError("sigma_applied_MPa must be non-negative.")
    if load_cov < 0:
        raise ValueError("load_cov must be non-negative.")

    mu_R = float(material.yield_MPa * material.weld_knockdown)
    cov_R = combined_strength_cov(material.yield_cov, material.weld_cov)
    sigma_R = float(mu_R * cov_R)
    mu_S = float(sigma_applied_MPa)
    sigma_S = float(load_cov * sigma_applied_MPa)

    if sigma_applied_MPa == 0.0:
        beta = float("inf")
        pf_ana = 0.0
        rel_ana = 1.0
        pf_mc = 0.0
        rel_mc = 1.0
    else:
        beta, pf_ana, rel_ana = analytical_reliability(mu_R, sigma_R, mu_S, sigma_S)
        pf_mc, _, _ = monte_carlo_failure_probability(
            mu_R, sigma_R, mu_S, sigma_S, n_samples=n_samples, seed=seed
        )
        rel_mc = float(1.0 - pf_mc)

    return ReliabilityResult(
        mu_R_MPa=mu_R,
        sigma_R_MPa=sigma_R,
        mu_S_MPa=mu_S,
        sigma_S_MPa=sigma_S,
        combined_cov_R=cov_R,
        beta=beta,
        pf_analytical=pf_ana,
        reliability=rel_ana,
        pf_mc=pf_mc,
        reliability_mc=rel_mc,
        mc_samples=n_samples,
    )
