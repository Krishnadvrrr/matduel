"""Unit tests for core/cost.py."""

import math
import pytest

from core.cost import compute_total_cost
from core.materials import Material


def test_total_cost_exact_formula():
    mat = Material("Mild Steel", 7850, 205, 250, 0.08, 100.0, 0.10, 0.85, 0.06, -0.62, 1.5, 0.10, "test")
    custom_cfg = {"Mild Steel": {"process_unit_inr": 1000.0, "tooling_inr": 1_000_000.0, "join_inr": 800.0}}
    cost = compute_total_cost(
        material=mat,
        mass_kg=20.0,
        annual_volume=10_000,
        extra_mitigation_cost_inr=250.0,
        cost_config=custom_cfg,
        base_repair_cost_inr=4000.0,
    )
    expected_mat = 20.0 * 100.0 * 1.10
    expected_proc = 1000.0 + 1_000_000.0 / 10_000
    expected_join = 800.0
    expected_repair = 0.10 * (4000.0 * 1.5)
    expected_total = expected_mat + expected_proc + expected_join + expected_repair + 250.0

    assert math.isclose(cost.material_cost_inr, expected_mat, rel_tol=1e-12)
    assert math.isclose(cost.process_cost_inr, expected_proc, rel_tol=1e-12)
    assert math.isclose(cost.expected_repair_cost_inr, expected_repair, rel_tol=1e-12)
    assert math.isclose(cost.total_cost_inr, expected_total, rel_tol=1e-12)


def test_cost_negative_mass_raises():
    mat = Material("X", 2700, 70, 250, 0.06, 200.0, 0.1, 0.8, 0.07, -0.75, 1.0, 0.05, "test")
    with pytest.raises(ValueError):
        compute_total_cost(mat, mass_kg=-1.0, annual_volume=1000)
