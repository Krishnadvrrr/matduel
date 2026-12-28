"""CSV and Markdown one-page report generators for MatDuel."""

from __future__ import annotations

import csv
import io

import config
from core.agents import SimulationOutput


def results_to_csv(output: SimulationOutput) -> str:
    """Serialize ranked evaluation results to CSV text."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "rank",
            "material",
            "thickness_mm",
            "mass_kg",
            "ashby_index",
            "cost_inr",
            "sigma_applied_MPa",
            "beta",
            "pf_analytical",
            "pf_mc",
            "reliability",
            "surv",
            "score",
            "p_best",
            "pareto",
            "main_risk",
            "mitigations",
            "verdict",
        ]
    )
    for idx, e in enumerate(output.evaluations, start=1):
        beta_str = "inf" if e.reliability.beta == float("inf") else f"{e.reliability.beta:.4f}"
        writer.writerow(
            [
                idx,
                e.material.name,
                f"{e.physics.thickness_m * 1000:.3f}",
                f"{e.physics.mass_kg:.3f}",
                f"{e.physics.ashby_index:.2f}",
                f"{e.cost.total_cost_inr:.2f}",
                f"{e.physics.sigma_applied_MPa:.3f}",
                beta_str,
                f"{e.reliability.pf_analytical:.6e}",
                f"{e.reliability.pf_mc:.6e}",
                f"{e.reliability.reliability:.6f}",
                f"{e.surv:.4f}",
                f"{e.score:.4f}",
                f"{e.p_best:.4f}",
                "Yes" if e.is_pareto else "No",
                e.main_risk,
                "; ".join(e.applied_mitigations) if e.applied_mitigations else "None",
                e.verdict,
            ]
        )
    return buf.getvalue()


def results_to_markdown(output: SimulationOutput) -> str:
    """Generate a concise one-page Markdown summary report."""
    spec = output.spec
    mode_label = "Two-agent MatDuel loop" if output.use_critic else "Single-agent baseline (no critic)"
    winner_name = output.winner.material.name if output.winner else "None (all rejected)"
    lines = [
        f"# MatDuel Screening Report — {spec.part_type.title()}",
        "",
        f"> **{config.DISCLAIMER_TEXT}**",
        "",
        "## Run Configuration",
        f"- **Mode**: {mode_label} ({'LLM prose rewrite' if output.llm_mode_used else 'offline rule-based'})",
        f"- **Geometry**: b = {spec.b_m:.2f} m, L = {spec.L_m:.2f} m",
        f"- **Targets**: Stiffness S = {spec.stiffness_N_m:,.0f} N/m, Load F = {spec.load_F_N:,.0f} N",
        f"- **Constraints**: Max mass = {spec.max_mass_kg:.1f} kg, Max cost = INR {spec.max_cost_inr:,.0f}",
        f"- **Joined to**: {spec.joined_to} | Annual volume: {spec.annual_volume:,}",
        f"- **Weights**: weight={spec.w_weight:.2f}, cost={spec.w_cost:.2f}, repair={spec.w_repair:.2f}",
        f"- **Monte Carlo runs**: {output.mc_confidence.n_runs:,} (seed={output.mc_confidence.seed})",
        "",
        "## Verdict",
        f"- **Recommended material**: {winner_name}",
        f"- **Judge termination**: {output.stop_reason}",
        "",
        "## Ranked Shortlist",
        "",
        "| Rank | Material | Mass (kg) | Cost (INR) | beta | Pf (FORM) | Surv | Score | P(best) | Verdict |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for idx, e in enumerate(output.evaluations, start=1):
        beta_str = "inf" if e.reliability.beta == float("inf") else f"{e.reliability.beta:.2f}"
        lines.append(
            f"| {idx} | {e.material.name} | {e.physics.mass_kg:.2f} | "
            f"{e.cost.total_cost_inr:,.0f} | {beta_str} | {e.reliability.pf_analytical:.2e} | "
            f"{e.surv:.3f} | {e.score:.3f} | {e.p_best * 100:.1f}% | {e.verdict} |"
        )
    lines.extend(["", "## Adversarial Debate Summary", ""])
    for msg in output.transcript:
        lines.append(f"- **Round {msg.round_num} — {msg.speaker} ({msg.headline})**: {msg.message}")
    lines.extend(["", "## Why Not the Others", ""])
    for item in output.why_not_others:
        lines.append(f"- **{item['material']}** ({item['verdict']}): {item['reason']}")
    lines.extend(
        [
            "",
            "---",
            "*Note: All material properties and cost parameters in this demo use textbook PLACEHOLDER values and must be replaced with cited supplier/handbook data before production use.*",
        ]
    )
    return "\n".join(lines)
