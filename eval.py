"""Benchmark evaluator for MatDuel comparing single-agent vs two-agent loop.

Loads 10 hand-written scenarios from ``data/benchmark_cases.csv`` (with
documented placeholder expected materials) and prints an accuracy table.

Run with:
    python3 eval.py
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, List

import config
from core.agents import run_matduel
from core.critic_rules import load_critic_rules
from core.materials import get_material_by_name, load_materials
from core.scoring import PartSpec


def load_benchmark_cases(path: str | Path | None = None) -> List[Dict[str, str]]:
    csv_path = Path(path) if path is not None else Path(config.BENCHMARK_CASES_CSV_PATH)
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def run_benchmark(n_mc_runs: int = 1000, seed: int = config.DEFAULT_RANDOM_SEED) -> None:
    materials = load_materials()
    rules = load_critic_rules()
    cases = load_benchmark_cases()

    single_hits = 0
    duel_hits = 0

    header = f"{'Case':<7} {'Expected':<20} {'Single-Agent':<20} {'OK':<4} {'MatDuel (2-Ag)':<20} {'OK':<4}"
    print(header)
    print("-" * len(header))

    for row in cases:
        spec = PartSpec(
            part_type=row["part_type"],
            b_m=float(row["b_m"]),
            L_m=float(row["L_m"]),
            stiffness_N_m=float(row["stiffness_N_m"]),
            load_F_N=float(row["load_F_N"]),
            max_mass_kg=float(row["max_mass_kg"]),
            max_cost_inr=float(row["max_cost_inr"]),
            annual_volume=int(row["annual_volume"]),
            joined_to=row["joined_to"],
            w_weight=float(row["w_weight"]),
            w_cost=float(row["w_cost"]),
            w_repair=float(row["w_repair"]),
        )
        joined_mat = get_material_by_name(materials, spec.joined_to)
        expected = row["expected_material"].strip()

        out_single = run_matduel(
            materials=materials,
            joined_to=joined_mat,
            rules=rules,
            spec=spec,
            use_critic=False,
            n_mc_runs=n_mc_runs,
            seed=seed,
        )
        out_duel = run_matduel(
            materials=materials,
            joined_to=joined_mat,
            rules=rules,
            spec=spec,
            use_critic=True,
            n_mc_runs=n_mc_runs,
            seed=seed,
        )

        pick_single = out_single.winner.material.name if out_single.winner else "None"
        pick_duel = out_duel.winner.material.name if out_duel.winner else "None"
        ok_single = pick_single.lower() == expected.lower()
        ok_duel = pick_duel.lower() == expected.lower()
        single_hits += int(ok_single)
        duel_hits += int(ok_duel)

        print(
            f"{row['case_id']:<7} {expected:<20} {pick_single:<20} "
            f"{'YES' if ok_single else 'NO':<4} {pick_duel:<20} {'YES' if ok_duel else 'NO':<4}"
        )

    total = len(cases)
    print("-" * len(header))
    print(f"Single-agent baseline accuracy: {single_hits}/{total} ({single_hits / total * 100:.1f}%)")
    print(f"Two-agent MatDuel accuracy:     {duel_hits}/{total} ({duel_hits / total * 100:.1f}%)")
    print("NOTE: Expected answers in data/benchmark_cases.csv are documented placeholders.")


if __name__ == "__main__":
    run_benchmark()
