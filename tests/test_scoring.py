"""Unit tests for core/scoring.py."""

import math

from core.critic_rules import load_critic_rules
from core.materials import Material, PartSpec
from core.scoring import (
    compute_final_score,
    compute_pareto_front,
    evaluate_all_candidates,
    min_max_normalize_lower_is_better,
    normalize_weights,
)


def test_min_max_normalize_and_identical_values():
    vals = min_max_normalize_lower_is_better([10.0, 20.0, 30.0])
    assert vals == [1.0, 0.5, 0.0]

    identical = min_max_normalize_lower_is_better([15.0, 15.0, 15.0])
    assert identical == [1.0, 1.0, 1.0]


def test_final_score_formula():
    utility, score = compute_final_score(
        reliability=0.95,
        survival=0.80,
        weights={"weight": 0.5, "cost": 0.3, "joining_repair": 0.2},
        norm_mass=0.8,
        norm_cost=0.6,
        norm_joining_repair=0.4,
    )
    expected_u = 0.5 * 0.8 + 0.3 * 0.6 + 0.2 * 0.4
    assert math.isclose(utility, expected_u, rel_tol=1e-12)
    assert math.isclose(score, 0.95 * 0.80 * expected_u, rel_tol=1e-12)


def test_normalize_weights_sums_to_one():
    w = normalize_weights({"weight": 2.0, "cost": 3.0, "joining_repair": 5.0})
    assert math.isclose(sum(w.values()), 1.0, rel_tol=1e-12)
    w_zero = normalize_weights({"weight": 0.0, "cost": 0.0, "joining_repair": 0.0})
    assert math.isclose(sum(w_zero.values()), 1.0, rel_tol=1e-12)


def test_pareto_front_and_rejection():
    pareto = compute_pareto_front([10, 20, 15, 30], [100, 80, 120, 90])
    # (10,100) and (20,80) dominate (15,120) and (30,90)
    assert pareto == [True, True, False, False]

    m1 = Material("Mild Steel", 7850, 205, 250, 0.08, 72, 0.10, 0.85, 0.06, -0.62, 1.0, 0.06, "test")
    m2 = Material("Aluminium 5052", 2680, 70, 193, 0.06, 265, 0.12, 0.80, 0.07, -0.78, 1.5, 0.07, "test")
    spec = PartSpec("Tray", 1.2, 1.6, 20_000.0, 2500.0, 45.0, 50_000.0, 100_000, "Mild Steel")
    evals = evaluate_all_candidates([m1, m2], spec, load_critic_rules(), {"weight": 0.5, "cost": 0.3, "joining_repair": 0.2}, mc_samples=200, seed=42)
    by_name = {e.material.name: e for e in evals}
    assert by_name["Mild Steel"].status == "rejected"
    assert "Mass" in by_name["Mild Steel"].rejection_reason
    assert by_name["Aluminium 5052"].status == "eligible"
