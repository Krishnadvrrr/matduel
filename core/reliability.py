"""First-Order Reliability Method (FORM) and Monte Carlo stress-strength model.

Formulas & assumptions:
- Strength R ~ Normal(mu_R, sigma_R):
    mu_R = yield_MPa * weld_knockdown
    combined_cov = sqrt(yield_cov^2 + weld_cov^2)
    sigma_R = mu_R * combined_cov
- Applied load stress S ~ Normal(mu_S, sigma_S):
    mu_S = sigma_applied_MPa
    sigma_S = LOAD_STRESS_COV * sigma_applied_MPa  (default 15%)
- Reliability index:
    beta = (mu_R - mu_S) / sqrt(sigma_R^2 + sigma_S^2)
- Failure probability:
    Pf = Phi(-beta)
    Rel = 1 - Pf

Special edge case:
When ``sigma_applied_MPa == 0`` (zero load), beta is set to ``+inf``,
``Pf = 0.0``, and ``Rel = 1.0``.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

import config


@dataclass(frozen=True)
class ReliabilityResult:
    """Analytical FORM reliability metrics plus MC comparison."""

    mu_R_MPa: float
    sigma_R_MPa: float
    mu_S_MPa: float
    sigma_S_MPa: float
    combined_cov: float
    beta: float
    pf_analytical: float
    reliability: float
    pf_mc: float


def normal_cdf(x: float) -> float:
    """Standard normal cumulative distribution function Phi(x)."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def compute_reliability_analytical(
    yield_MPa: float,
    yield_cov: float,
    weld_knockdown: float,
    weld_cov: float,
    sigma_applied_MPa: float,
    load_cov: float | None = None,
) -> tuple[float, float, float, float, float, float, float, float]:
    """Compute analytical strength-load reliability parameters.

    Returns:
        (mu_R, sigma_R, mu_S, sigma_S, combined_cov, beta, pf, reliability)
    """
    if yield_MPa <= 0:
        raise ValueError("Yield strength must be positive.")
    if not (0 < weld_knockdown <= 1.0):
        raise ValueError("weld_knockdown must be in (0, 1].")
    if yield_cov < 0 or weld_cov < 0:
        raise ValueError("COVs cannot be negative.")
    if sigma_applied_MPa < 0:
        raise ValueError("Applied stress cannot be negative.")

    eff_load_cov = config.LOAD_STRESS_COV if load_cov is None else load_cov
    mu_R = yield_MPa * weld_knockdown
    combined_cov = math.hypot(yield_cov, weld_cov)
    sigma_R = max(mu_R * combined_cov, config.MIN_STD_PA)
    mu_S = sigma_applied_MPa
    sigma_S = eff_load_cov * sigma_applied_MPa

    if sigma_applied_MPa == 0.0:
        return (mu_R, sigma_R, 0.0, 0.0, combined_cov, float("inf"), 0.0, 1.0)

    denom = math.hypot(sigma_R, sigma_S)
    beta = (mu_R - mu_S) / denom
    pf = min(max(normal_cdf(-beta), 0.0), 1.0)
    reliability = 1.0 - pf
    return (mu_R, sigma_R, mu_S, sigma_S, combined_cov, beta, pf, reliability)


def compute_pf_monte_carlo(
    mu_R_MPa: float,
    sigma_R_MPa: float,
    mu_S_MPa: float,
    sigma_S_MPa: float,
    n_samples: int | None = None,
    seed: int | None = None,
) -> float:
    """Estimate failure probability P(R - S < 0) via Monte Carlo sampling.

    Uses NumPy when installed for speed and falls back cleanly to Python's
    seeded ``random.Random`` generator so tests run everywhere.
    """
    if mu_S_MPa == 0.0 and sigma_S_MPa == 0.0:
        return 0.0

    runs = config.DEFAULT_MC_RUNS if n_samples is None else int(n_samples)
    if runs <= 0:
        raise ValueError("n_samples must be positive.")

    eff_seed = config.DEFAULT_RANDOM_SEED if seed is None else int(seed)

    try:
        import numpy as np  # type: ignore

        rng = np.random.default_rng(eff_seed)
        r_samples = rng.normal(mu_R_MPa, sigma_R_MPa, size=runs)
        s_samples = rng.normal(mu_S_MPa, sigma_S_MPa, size=runs)
        return float(np.mean(r_samples < s_samples))
    except ImportError:
        rng_py = random.Random(eff_seed)
        failures = 0
        for _ in range(runs):
            r_val = rng_py.gauss(mu_R_MPa, sigma_R_MPa)
            s_val = rng_py.gauss(mu_S_MPa, sigma_S_MPa)
            if r_val < s_val:
                failures += 1
        return failures / float(runs)


def evaluate_reliability(
    yield_MPa: float,
    yield_cov: float,
    weld_knockdown: float,
    weld_cov: float,
    sigma_applied_MPa: float,
    n_mc_samples: int | None = None,
    seed: int | None = None,
) -> ReliabilityResult:
    """Compute both analytical FORM and Monte Carlo reliability metrics."""
    mu_R, sigma_R, mu_S, sigma_S, combined_cov, beta, pf, rel = (
        compute_reliability_analytical(
            yield_MPa=yield_MPa,
            yield_cov=yield_cov,
            weld_knockdown=weld_knockdown,
            weld_cov=weld_cov,
            sigma_applied_MPa=sigma_applied_MPa,
        )
    )
    pf_mc = compute_pf_monte_carlo(
        mu_R_MPa=mu_R,
        sigma_R_MPa=sigma_R,
        mu_S_MPa=mu_S,
        sigma_S_MPa=sigma_S,
        n_samples=n_mc_samples,
        seed=seed,
    )
    return ReliabilityResult(
        mu_R_MPa=mu_R,
        sigma_R_MPa=sigma_R,
        mu_S_MPa=mu_S,
        sigma_S_MPa=sigma_S,
        combined_cov=combined_cov,
        beta=beta,
        pf_analytical=pf,
        reliability=rel,
        pf_mc=pf_mc,
    )
