"""Unit tests for core/reliability.py."""

import math
from scipy.stats import norm

from core.materials import Material
from core.reliability import (
    analytical_reliability,
    combined_strength_cov,
    evaluate_reliability,
)


def test_analytical_reliability_exact():
    mu_R, sigma_R = 200.0, 20.0
    mu_S, sigma_S = 140.0, 21.0
    beta, pf, rel = analytical_reliability(mu_R, sigma_R, mu_S, sigma_S)
    expected_beta = (200.0 - 140.0) / math.sqrt(20.0**2 + 21.0**2)
    assert math.isclose(beta, expected_beta, rel_tol=1e-12)
    assert math.isclose(pf, norm.cdf(-expected_beta), rel_tol=1e-12)
    assert math.isclose(rel, 1.0 - pf, rel_tol=1e-12)


def test_zero_load_reliability_is_one():
    mat = Material("Al", 2700, 69, 276, 0.06, 280, 0.15, 0.66, 0.09, -0.76, 1.6, 0.08, "test")
    res = evaluate_reliability(mat, sigma_applied_MPa=0.0, n_samples=1000, seed=42)
    assert math.isinf(res.beta) and res.beta > 0
    assert res.pf_analytical == 0.0
    assert res.pf_mc == 0.0
    assert res.reliability == 1.0


def test_mc_pf_agrees_with_analytical():
    mat = Material("Test", 7850, 205, 250, 0.08, 72, 0.10, 0.85, 0.06, -0.62, 1.0, 0.06, "test")
    res = evaluate_reliability(mat, sigma_applied_MPa=180.0, n_samples=50_000, seed=123)
    assert math.isclose(res.combined_cov_R, combined_strength_cov(0.08, 0.06), rel_tol=1e-12)
    assert abs(res.pf_mc - res.pf_analytical) < 0.01


def test_deterministic_zero_variance_edge_case():
    beta, pf, rel = analytical_reliability(100.0, 0.0, 100.0, 0.0)
    assert beta == 0.0 and pf == 0.5 and rel == 0.5
    beta2, pf2, rel2 = analytical_reliability(120.0, 0.0, 100.0, 0.0)
    assert math.isinf(beta2) and pf2 == 0.0 and rel2 == 1.0
