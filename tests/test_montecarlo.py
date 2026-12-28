"""Unit tests for core/montecarlo.py."""

import math

from core.critic_rules import load_critic_rules
from core.materials import PartSpec, load_materials
from core.montecarlo import run_ranking_monte_carlo


def test_montecarlo_reproducible_and_sums_to_one():
    materials = load_materials()
    rules = load_critic_rules()
    spec = PartSpec("Battery Tray", 1.2, 1.6, 20_000.0, 2500.0, 55.0, 25_000.0, 100_000, "Mild Steel")
    weights = {"weight": 0.45, "cost": 0.35, "joining_repair": 0.20}

    res1 = run_ranking_monte_carlo(materials, spec, rules, weights, n_runs=1500, seed=99)
    res2 = run_ranking_monte_carlo(materials, spec, rules, weights, n_runs=1500, seed=99)

    assert res1.p_best == res2.p_best
    assert math.isclose(sum(res1.p_best.values()), 1.0, rel_tol=1e-12)
    assert sum(res1.win_counts.values()) == 1500
