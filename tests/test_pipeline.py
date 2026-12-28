"""Unit tests for every formula and edge case in MatDuel.

Run with either:
    python3 -m unittest tests/test_pipeline.py
or:
    pytest
"""

from __future__ import annotations

import math
import unittest

import config
from core.agents import run_matduel
from core.cost import compute_cost_breakdown
from core.critic_rules import (
    compute_galvanic_probability,
    compute_survival,
    evaluate_flaws,
    load_critic_rules,
)
from core.materials import get_material_by_name, load_materials
from core.montecarlo import run_confidence_simulation
from core.physics import (
    compute_applied_stress_MPa,
    compute_ashby_index,
    compute_mass,
    compute_thickness_for_stiffness,
)
from core.reliability import (
    compute_pf_monte_carlo,
    compute_reliability_analytical,
    normal_cdf,
)
from core.scoring import (
    PartSpec,
    evaluate_all_candidates,
    min_max_normalize_lower_better,
    normalize_weights,
)


class TestMatDuelPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.materials = load_materials()
        cls.rules = load_critic_rules()

    def test_thickness_mass_ashby_physics(self) -> None:
        # S = 4 * E * b * t^3 / L^3  => round-trip check
        b, L, E_GPa, S = 1.2, 1.6, 69.0, 10_000.0
        t = compute_thickness_for_stiffness(S, L, b, E_GPa)
        recovered_S = 4.0 * (E_GPa * 1e9) * b * (t**3) / (L**3)
        self.assertAlmostEqual(recovered_S, S, places=4)

        mass = compute_mass(2700.0, b, L, t)
        self.assertAlmostEqual(mass, 2700.0 * b * L * t, places=6)

        ashby = compute_ashby_index(2700.0, 69.0)
        self.assertAlmostEqual(ashby, 2700.0 / (69.0 ** (1.0 / 3.0)), places=6)

    def test_applied_stress_and_zero_load(self) -> None:
        sigma_zero = compute_applied_stress_MPa(0.0, 1.6, 1.2, 0.005)
        self.assertEqual(sigma_zero, 0.0)

        sigma = compute_applied_stress_MPa(900.0, 1.6, 1.2, 0.005)
        expected_MPa = (3.0 * 900.0 * 1.6 / (2.0 * 1.2 * (0.005**2))) / 1e6
        self.assertAlmostEqual(sigma, expected_MPa, places=6)

    def test_cost_breakdown_formula(self) -> None:
        cb = compute_cost_breakdown(
            material_name="mild steel",
            mass_kg=50.0,
            price_inr_per_kg=72.0,
            scrap_fraction=0.12,
            repair_cost_factor=1.0,
            p_damage=0.08,
            annual_volume=50_000,
            extra_mitigation_cost_inr=1000.0,
        )
        expected_mat = 50.0 * 72.0 * 1.12
        self.assertAlmostEqual(cb.material_cost_inr, expected_mat, places=5)
        self.assertAlmostEqual(cb.mitigation_cost_inr, 1000.0, places=5)
        self.assertAlmostEqual(
            cb.total_cost_inr,
            cb.material_cost_inr
            + cb.process_cost_inr
            + cb.join_cost_inr
            + cb.expected_repair_cost_inr
            + 1000.0,
            places=5,
        )

    def test_reliability_analytical_and_mc_agreement(self) -> None:
        # Zero load edge case
        _, _, _, _, _, beta_z, pf_z, rel_z = compute_reliability_analytical(
            yield_MPa=250.0,
            yield_cov=0.08,
            weld_knockdown=0.90,
            weld_cov=0.10,
            sigma_applied_MPa=0.0,
        )
        self.assertTrue(math.isinf(beta_z))
        self.assertEqual(pf_z, 0.0)
        self.assertEqual(rel_z, 1.0)

        # Standard normal CDF sanity
        self.assertAlmostEqual(normal_cdf(0.0), 0.5, places=7)

        # Non-trivial stress case: FORM Pf and MC Pf agree closely
        mu_R, sigma_R, mu_S, sigma_S, _, beta, pf_form, rel = (
            compute_reliability_analytical(
                yield_MPa=250.0,
                yield_cov=0.08,
                weld_knockdown=0.80,
                weld_cov=0.10,
                sigma_applied_MPa=150.0,
            )
        )
        self.assertAlmostEqual(rel, 1.0 - pf_form, places=9)
        pf_mc = compute_pf_monte_carlo(mu_R, sigma_R, mu_S, sigma_S, n_samples=20_000, seed=123)
        self.assertAlmostEqual(pf_mc, pf_form, delta=0.015)
        self.assertGreater(beta, 0.0)

    def test_galvanic_identical_and_dissimilar(self) -> None:
        # Identical material -> zero galvanic flaw probability
        self.assertEqual(compute_galvanic_probability(-0.60, -0.60), 0.0)

        # At exact midpoint dE0 -> probability = 0.5
        p_mid = compute_galvanic_probability(
            0.0, config.GALVANIC_MIDPOINT_DE0_V
        )
        self.assertAlmostEqual(p_mid, 0.5, places=7)

        # Large dE (Mg vs mild steel: 0.95 V) -> near 1.0
        p_large = compute_galvanic_probability(-1.55, -0.60)
        self.assertGreater(p_large, 0.99)

    def test_identical_material_no_intermetallic_or_galvanic_flaw(self) -> None:
        steel = get_material_by_name(self.materials, "mild steel")
        flaws, surv = evaluate_flaws(steel, steel, self.rules)
        flaw_ids = {f.id for f in flaws}
        self.assertNotIn("galvanic_corrosion", flaw_ids)
        self.assertNotIn("brittle_intermetallic_joint", flaw_ids)
        self.assertEqual(surv, 1.0)
        self.assertEqual(compute_survival(flaws), 1.0)

    def test_normalization_and_weights(self) -> None:
        self.assertEqual(min_max_normalize_lower_better([5.0, 5.0, 5.0]), [1.0, 1.0, 1.0])
        norm = min_max_normalize_lower_better([10.0, 20.0, 30.0])
        self.assertAlmostEqual(norm[0], 1.0)
        self.assertAlmostEqual(norm[1], 0.5)
        self.assertAlmostEqual(norm[2], 0.0)

        ww, wc, wr = normalize_weights(2.0, 1.0, 1.0)
        self.assertAlmostEqual(ww + wc + wr, 1.0, places=9)

    def test_rejection_and_all_rejected_edge_case(self) -> None:
        steel = get_material_by_name(self.materials, "mild steel")
        impossible_spec = PartSpec(
            part_type="battery tray",
            b_m=1.2,
            L_m=1.6,
            stiffness_N_m=10_000.0,
            load_F_N=900.0,
            max_mass_kg=1.0,
            max_cost_inr=100.0,
            annual_volume=50_000,
            joined_to="mild steel",
            w_weight=0.45,
            w_cost=0.35,
            w_repair=0.20,
        )
        out = run_matduel(
            self.materials,
            steel,
            self.rules,
            impossible_spec,
            use_critic=True,
            n_mc_runs=500,
            seed=42,
        )
        self.assertIsNone(out.winner)
        self.assertTrue(all(e.rejected for e in out.evaluations))
        self.assertEqual(out.mc_confidence.all_rejected_share, 1.0)

    def test_deterministic_seeded_duel_and_baseline_difference(self) -> None:
        preset = config.PART_PRESETS["battery tray"]
        spec = PartSpec(
            part_type=preset.part_type,
            b_m=preset.b_m,
            L_m=preset.L_m,
            stiffness_N_m=preset.stiffness_N_m,
            load_F_N=preset.load_F_N,
            max_mass_kg=preset.max_mass_kg,
            max_cost_inr=preset.max_cost_inr,
            annual_volume=preset.annual_volume,
            joined_to=preset.joined_to,
            w_weight=preset.w_weight,
            w_cost=preset.w_cost,
            w_repair=preset.w_repair,
        )
        steel = get_material_by_name(self.materials, preset.joined_to)
        out_a = run_matduel(self.materials, steel, self.rules, spec, use_critic=True, n_mc_runs=800, seed=77)
        out_b = run_matduel(self.materials, steel, self.rules, spec, use_critic=True, n_mc_runs=800, seed=77)

        self.assertIsNotNone(out_a.winner)
        self.assertEqual(out_a.winner.material.name, out_b.winner.material.name)
        self.assertAlmostEqual(out_a.winner.p_best, out_b.winner.p_best, places=6)
        self.assertTrue(any(m.speaker == "Critic" for m in out_a.transcript))

        # Check probabilities sum to 1.0 across candidates
        p_sum = sum(out_a.mc_confidence.p_best_by_material.values())
        self.assertAlmostEqual(p_sum, 1.0, places=6)

        # Baseline skips critic loop
        out_base = run_matduel(self.materials, steel, self.rules, spec, use_critic=False, n_mc_runs=500, seed=77)
        self.assertFalse(any(m.speaker == "Critic" for m in out_base.transcript))

    def test_evaluate_all_and_mc_standalone(self) -> None:
        steel = get_material_by_name(self.materials, "mild steel")
        preset = config.PART_PRESETS["bracket"]
        spec = PartSpec(
            part_type=preset.part_type,
            b_m=preset.b_m,
            L_m=preset.L_m,
            stiffness_N_m=preset.stiffness_N_m,
            load_F_N=preset.load_F_N,
            max_mass_kg=preset.max_mass_kg,
            max_cost_inr=preset.max_cost_inr,
            annual_volume=preset.annual_volume,
            joined_to=preset.joined_to,
            w_weight=preset.w_weight,
            w_cost=preset.w_cost,
            w_repair=preset.w_repair,
        )
        evals = evaluate_all_candidates(self.materials, steel, self.rules, spec, n_mc_samples=500, seed=42)
        self.assertEqual(len(evals), len(self.materials))
        mc = run_confidence_simulation(evals, spec, n_runs=500, seed=42)
        self.assertGreater(len(mc.winner_strength_samples_MPa), 0)


if __name__ == "__main__":
    unittest.main()
