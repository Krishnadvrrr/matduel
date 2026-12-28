"""Unit tests for core/critic_rules.py."""

import math
import pytest

import config
from core.critic_rules import (
    compute_survival,
    evaluate_critic,
    galvanic_flaw_probability,
    load_critic_rules,
    safe_eval_condition,
)
from core.materials import Material


def test_galvanic_logistic_formula_and_identical_materials():
    p_same = galvanic_flaw_probability(-0.62, -0.62, a=10.0, dE0=0.50)
    expected_same = 1.0 / (1.0 + math.exp(10.0 * 0.50))
    assert math.isclose(p_same, expected_same, rel_tol=1e-12)
    assert p_same < 0.01

    p_mid = galvanic_flaw_probability(-1.12, -0.62, a=10.0, dE0=0.50)
    assert math.isclose(p_mid, 0.5, rel_tol=1e-12)

    p_high = galvanic_flaw_probability(-1.50, -0.62, a=10.0, dE0=0.50)
    assert p_high > 0.95


def test_compute_survival_product():
    surv = compute_survival([0.2, 0.25, 0.1])
    assert math.isclose(surv, 0.8 * 0.75 * 0.9, rel_tol=1e-12)


def test_safe_eval_condition_blocks_unsafe_calls():
    assert safe_eval_condition("x > 5 and y in ('a', 'b')", {"x": 10, "y": "a"}) is True
    assert safe_eval_condition("abs(dE) >= 0.5", {"dE": -0.6}) is True
    with pytest.raises(ValueError):
        safe_eval_condition("__import__('os').system('echo hi')", {})


def test_critic_rules_load_and_mitigation_reduces_pk():
    rules = load_critic_rules()
    assert len(rules) >= 6
    al6061 = Material("Aluminium 6061-T6", 2700, 69, 276, 0.06, 280, 0.15, 0.66, 0.09, -0.76, 1.6, 0.08, "test")
    steel = Material("Mild Steel", 7850, 205, 250, 0.08, 72, 0.10, 0.85, 0.06, -0.62, 1.0, 0.06, "test")

    unmit = evaluate_critic(al6061, steel, rules)
    assert any(f.rule_id == "brittle_intermetallic_al_steel" for f in unmit.flaws)

    mit = evaluate_critic(al6061, steel, rules, applied_mitigations={"brittle_intermetallic_al_steel"})
    assert mit.survival > unmit.survival
    assert config.GALVANIC_LOGISTIC_A > 0
