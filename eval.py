"""Benchmark script comparing single-agent baseline vs. two-agent MatDuel loop.

Run with:
    python eval.py
"""

from __future__ import annotations

import pandas as pd

import config
from core.agents import run_battle
from core.critic_rules import load_critic_rules
from core.materials import PartSpec, load_materials


def run_benchmark(mc_runs: int = 1000, seed: int = config.DEFAULT_SEED) -> pd.DataFrame:
    """Evaluate all 10 hand-written cases in data/benchmark_cases.csv."""
    materials = load_materials()
    rules = load_critic_rules()
    cases_df = pd.read_csv(config.BENCHMARK_CSV)

    rows = []
    for row in cases_df.to_dict(orient="records"):
        spec = PartSpec(
            part_type=str(row["part_name"]),
            width_m=float(row["width_m"]),
            length_m=float(row["length_m"]),
            stiffness_n_per_m=float(row["stiffness_n_per_m"]),
            load_n=float(row["load_n"]),
            max_mass_kg=float(row["max_mass_kg"]),
            max_cost_inr=float(row["max_cost_inr"]),
            annual_volume=int(row["annual_volume"]),
            joined_to=str(row["joined_to"]),
        )
        weights = {
            "weight": float(row["w_weight"]),
            "cost": float(row["w_cost"]),
            "joining_repair": float(row["w_joining_repair"]),
        }
        expected = str(row["expected_material"]).strip()

        baseline = run_battle(
            materials=materials,
            spec=spec,
            rules=rules,
            weights=weights,
            use_critic=False,
            mc_runs=mc_runs,
            seed=seed,
        )
        two_agent = run_battle(
            materials=materials,
            spec=spec,
            rules=rules,
            weights=weights,
            use_critic=True,
            mc_runs=mc_runs,
            seed=seed,
        )
        base_pick = baseline.winner.material.name if baseline.winner else "None"
        duel_pick = two_agent.winner.material.name if two_agent.winner else "None"

        rows.append(
            {
                "Case": int(row["case_id"]),
                "Part Scenario": spec.part_type,
                "Expected (Placeholder)": expected,
                "Single-Agent Pick": base_pick,
                "Baseline OK": base_pick == expected,
                "Two-Agent Pick": duel_pick,
                "MatDuel OK": duel_pick == expected,
                "Rounds": len(two_agent.rounds),
                "Final Surv": round(two_agent.winner.critic.survival, 3) if two_agent.winner else 0.0,
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    print(f"MatDuel Benchmark Evaluation — {config.DISCLAIMER_TEXT}")
    print("NOTE: Expected materials in data/benchmark_cases.csv are PLACEHOLDER labels.\n")

    results = run_benchmark()
    print(results.to_string(index=False))

    total = len(results)
    base_hits = int(results["Baseline OK"].sum())
    duel_hits = int(results["MatDuel OK"].sum())
    print("\n--- Accuracy Summary ---")
    summary = pd.DataFrame(
        [
            {"Method": "Single-Agent Baseline (No Critic)", "Matches": f"{base_hits}/{total}", "Accuracy (%)": round(100.0 * base_hits / total, 1)},
            {"Method": "Two-Agent MatDuel (Proposer vs Critic)", "Matches": f"{duel_hits}/{total}", "Accuracy (%)": round(100.0 * duel_hits / total, 1)},
        ]
    )
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
