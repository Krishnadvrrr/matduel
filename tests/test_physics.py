"""Unit tests for core/physics.py."""

import math
import pytest

from core.materials import Material, PartSpec
from core.physics import (
    applied_bending_stress_MPa,
    ashby_index_bending_plate,
    compute_mass,
    evaluate_physics,
    thickness_for_stiffness,
)


def test_thickness_for_stiffness_matches_inverse():
    S = 20_000.0
    L = 1.6
    b = 1.2
    E_GPa = 70.0
    t = thickness_for_stiffness(S, L, b, E_GPa)
    # Check inverse stiffness formula S = 4 * E * b * t^3 / L^3
    reconstructed_S = 4.0 * (E_GPa * 1e9) * b * (t**3) / (L**3)
    assert math.isclose(reconstructed_S, S, rel_tol=1e-9)


def test_compute_mass_and_ashby():
    m = compute_mass(density_kg_m3=2700.0, width_m=1.2, length_m=1.6, thickness_m=0.005)
    assert math.isclose(m, 2700.0 * 1.2 * 1.6 * 0.005, rel_tol=1e-12)

    ashby = ashby_index_bending_plate(2700.0, 69.0)
    assert math.isclose(ashby, 2700.0 / (69.0 ** (1.0 / 3.0)), rel_tol=1e-12)


def test_applied_bending_stress_formula_and_zero_load():
    F = 2500.0
    L = 1.6
    b = 1.2
    t = 0.006
    expected_MPa = (3.0 * F * L) / (2.0 * b * (t**2)) / 1e6
    assert math.isclose(applied_bending_stress_MPa(F, L, b, t), expected_MPa, rel_tol=1e-12)
    assert applied_bending_stress_MPa(0.0, L, b, t) == 0.0


def test_invalid_inputs_raise():
    with pytest.raises(ValueError):
        thickness_for_stiffness(0.0, 1.0, 1.0, 70.0)
    with pytest.raises(ValueError):
        applied_bending_stress_MPa(-10.0, 1.0, 1.0, 0.005)


def test_evaluate_physics_identical_materials_match():
    mat = Material("A", 2700, 70, 250, 0.06, 250, 0.1, 0.8, 0.07, -0.75, 1.5, 0.05, "test")
    spec = PartSpec("Test", 1.0, 1.5, 15_000.0, 1000.0, 50.0, 20_000.0, 10_000, "A")
    res1 = evaluate_physics(mat, spec)
    res2 = evaluate_physics(mat.with_overrides(name="B"), spec)
    assert res1 == res2
