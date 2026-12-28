"""MatDuel Streamlit application.

Run with:
    streamlit run app.py
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
from core.agents import BattleResult, run_battle
from core.critic_rules import load_critic_rules
from core.materials import PartSpec, load_materials
from core.reliability import monte_carlo_failure_probability
from core.scoring import CandidateEvaluation, evaluations_to_dataframe, normalize_weights

st.set_page_config(
    page_title="MatDuel — Automotive Material Pre-Screening",
    page_icon="⚔️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Subtle dark/clean engineering card styling
st.markdown(
    """
    <style>
    .disclaimer-banner {
        background: linear-gradient(90deg, #fff4e5 0%, #ffe8cc 100%);
        border-left: 5px solid #d97706;
        color: #7c2d12;
        padding: 10px 16px;
        border-radius: 6px;
        font-weight: 600;
        margin-bottom: 14px;
    }
    .agent-card-proposer {
        background: #f0f9ff;
        border-left: 4px solid #0284c7;
        padding: 12px 14px;
        border-radius: 8px;
        margin-bottom: 10px;
        color: #0c4a6e;
    }
    .agent-card-critic {
        background: #fef2f2;
        border-left: 4px solid #dc2626;
        padding: 12px 14px;
        border-radius: 8px;
        margin-bottom: 10px;
        color: #7f1d1d;
    }
    .judge-banner {
        background: #f8fafc;
        border: 1px solid #cbd5e1;
        border-radius: 6px;
        padding: 8px 12px;
        font-size: 0.9rem;
        color: #334155;
        margin-bottom: 14px;
    }
    .why-card {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 10px 14px;
        margin-bottom: 8px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _apply_preset_to_state(preset_name: str) -> None:
    preset = config.PART_PRESETS[preset_name]
    st.session_state["width_m"] = preset.width_m
    st.session_state["length_m"] = preset.length_m
    st.session_state["stiffness_n_per_m"] = preset.stiffness_n_per_m
    st.session_state["load_n"] = preset.load_n
    st.session_state["max_mass_kg"] = preset.max_mass_kg
    st.session_state["max_cost_inr"] = preset.max_cost_inr
    st.session_state["annual_volume"] = preset.annual_volume
    st.session_state["joined_to"] = preset.joined_to


def _build_markdown_report(
    spec: PartSpec,
    weights: dict[str, float],
    battle: BattleResult,
    df: pd.DataFrame,
    baseline_winner_name: str | None,
) -> str:
    w_norm = normalize_weights(weights)
    winner = battle.winner
    lines = [
        "# MatDuel Pre-Screening Report",
        "",
        f"> **{config.DISCLAIMER_TEXT}**",
        "",
        "## Part Specification",
        f"- **Part type:** {spec.part_type}",
        f"- **Dimensions (b × L):** {spec.width_m:.2f} m × {spec.length_m:.2f} m",
        f"- **Required bending stiffness S:** {spec.stiffness_n_per_m:,.0f} N/m",
        f"- **Applied central load F:** {spec.load_n:,.0f} N",
        f"- **Constraints:** Mass <= {spec.max_mass_kg:.1f} kg | Cost <= INR {spec.max_cost_inr:,.0f}",
        f"- **Annual volume:** {spec.annual_volume:,}",
        f"- **Joined-to material:** {spec.joined_to}",
        (
            f"- **Normalized weights:** weight={w_norm['weight']:.2f}, "
            f"cost={w_norm['cost']:.2f}, joining/repair={w_norm['joining_repair']:.2f}"
        ),
        f"- **Mode:** {'Two-agent (Proposer vs Critic)' if battle.use_critic else 'Single-agent baseline'} ({battle.llm_status})",
        "",
        "## Recommendation",
    ]
    if winner is not None:
        beta_str = "inf" if np.isinf(winner.reliability.beta) else f"{winner.reliability.beta:.2f}"
        lines.extend(
            [
                f"- **Winner:** {winner.material.name}",
                f"- **Recommended joining method:** {winner.join_method}",
                f"- **Mass:** {winner.physics.mass_kg:.2f} kg (thickness {winner.physics.thickness_m*1000:.2f} mm, Ashby {winner.physics.ashby_index:.1f})",
                f"- **Total cost:** INR {winner.cost.total_cost_inr:,.0f}",
                f"- **Reliability:** beta={beta_str}, Pf(analytical)={winner.reliability.pf_analytical:.4e}, Pf(MC)={winner.reliability.pf_mc:.4e}",
                f"- **Critic survival:** {winner.critic.survival:.3f}",
                f"- **Confidence P(best):** {winner.p_best*100:.1f}% ({battle.mc_result.n_runs:,} MC runs)",
                f"- **Judge stop reason:** {battle.stopped_reason}",
            ]
        )
        if baseline_winner_name is not None:
            lines.append(f"- **Single-agent baseline winner (no critic):** {baseline_winner_name}")
    else:
        lines.append("- **Winner:** None (all candidates rejected by mass or cost constraints).")

    lines.extend(["", "## Ranked Candidates", ""])
    display_cols = [
        "Rank",
        "Material",
        "Verdict",
        "Mass (kg)",
        "Total Cost (INR)",
        "Beta",
        "Surv",
        "Final Score",
        "P(best)",
        "Main Risk",
    ]
    header = "| " + " | ".join(display_cols) + " |"
    sep = "| " + " | ".join(["---"] * len(display_cols)) + " |"
    lines.append(header)
    lines.append(sep)
    for _, row in df[display_cols].iterrows():
        lines.append("| " + " | ".join(str(row[c]) for c in display_cols) + " |")

    lines.extend(["", "## Why Not the Others", ""])
    winner_name = winner.material.name if winner else None
    for ev in battle.final_evaluations:
        if ev.material.name == winner_name:
            continue
        if ev.status == "rejected":
            lines.append(f"- **{ev.material.name} (Rejected):** {ev.rejection_reason}")
        else:
            lines.append(
                f"- **{ev.material.name} (Eligible runner-up):** Score {ev.final_score:.4f}, "
                f"Surv {ev.critic.survival:.3f}, main risk: {ev.critic.main_risk}"
            )

    lines.extend(
        [
            "",
            "## Battle Summary",
            "",
        ]
    )
    for r in battle.rounds:
        lines.append(f"### Round {r.round_num}")
        lines.append(f"- **Proposer:** {r.proposer_message.text}")
        lines.append(f"- **Critic:** {r.critic_message.text}")
        if r.mitigation_action:
            lines.append(f"- **Mitigation:** {r.mitigation_action}")
        if r.stopped_reason:
            lines.append(f"- **Judge:** {r.stopped_reason}")
        lines.append("")

    lines.append(
        "*Note: Material properties, cost figures, embodied carbon, and flaw probabilities "
        "include PLACEHOLDER defaults and must be replaced with cited data before engineering sign-off.*"
    )
    return "\n".join(lines)


def _plot_mass_vs_cost(evals: list[CandidateEvaluation], spec: PartSpec) -> go.Figure:
    fig = go.Figure()

    eligible = [e for e in evals if e.status == "eligible"]
    rejected = [e for e in evals if e.status == "rejected"]

    if eligible:
        fig.add_trace(
            go.Scatter(
                x=[e.physics.mass_kg for e in eligible],
                y=[e.cost.total_cost_inr for e in eligible],
                mode="markers+text",
                text=[e.material.name for e in eligible],
                textposition="top center",
                name="Eligible",
                marker=dict(
                    size=[14 if e.is_pareto else 10 for e in eligible],
                    color="#0284c7",
                    symbol=["diamond" if e.is_pareto else "circle" for e in eligible],
                    line=dict(width=1.5, color="#ffffff"),
                ),
                hovertemplate="<b>%{text}</b><br>Mass: %{x:.2f} kg<br>Cost: INR %{y:,.0f}<extra></extra>",
            )
        )

    if rejected:
        fig.add_trace(
            go.Scatter(
                x=[e.physics.mass_kg for e in rejected],
                y=[e.cost.total_cost_inr for e in rejected],
                mode="markers+text",
                text=[e.material.name for e in rejected],
                textposition="top center",
                name="Rejected",
                marker=dict(size=10, color="#94a3b8", symbol="x"),
                hovertemplate="<b>%{text} (Rejected)</b><br>Mass: %{x:.2f} kg<br>Cost: INR %{y:,.0f}<extra></extra>",
            )
        )

    pareto_pts = sorted(
        [(e.physics.mass_kg, e.cost.total_cost_inr, e.material.name) for e in evals if e.is_pareto],
        key=lambda p: p[0],
    )
    if pareto_pts:
        fig.add_trace(
            go.Scatter(
                x=[p[0] for p in pareto_pts],
                y=[p[1] for p in pareto_pts],
                mode="lines",
                name="Pareto Front",
                line=dict(color="#16a34a", width=2, dash="dash"),
                hoverinfo="skip",
            )
        )

    fig.add_vline(
        x=spec.max_mass_kg,
        line_dash="dot",
        line_color="#dc2626",
        annotation_text=f"Max Mass ({spec.max_mass_kg:.0f} kg)",
        annotation_position="top right",
    )
    fig.add_hline(
        y=spec.max_cost_inr,
        line_dash="dot",
        line_color="#d97706",
        annotation_text=f"Max Cost (INR {spec.max_cost_inr:,.0f})",
        annotation_position="bottom right",
    )

    fig.update_layout(
        title="Mass vs. Total Cost (Pareto Front Highlighted)",
        xaxis_title="Panel Mass (kg)",
        yaxis_title="Total Cost per Part (INR)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        height=420,
        margin=dict(l=40, r=20, t=60, b=40),
    )
    return fig


def _plot_p_best(evals: list[CandidateEvaluation]) -> go.Figure:
    ordered = sorted(evals, key=lambda e: e.p_best, reverse=True)
    names = [e.material.name for e in ordered]
    probs = [e.p_best * 100.0 for e in ordered]
    colors = ["#0284c7" if e.status == "eligible" else "#cbd5e1" for e in ordered]

    fig = go.Figure(
        go.Bar(
            x=names,
            y=probs,
            marker_color=colors,
            text=[f"{p:.1f}%" for p in probs],
            textposition="outside",
            hovertemplate="<b>%{x}</b><br>P(best): %{y:.2f}%<extra></extra>",
        )
    )
    fig.update_layout(
        title="Ranking Confidence: P(best) Across Monte Carlo Runs",
        yaxis_title="Probability of Ranking #1 (%)",
        xaxis_title="Candidate Material",
        yaxis=dict(range=[0, max(max(probs, default=10.0) * 1.18, 10.0)]),
        height=420,
        margin=dict(l=40, r=20, t=60, b=60),
    )
    return fig


def _plot_strength_vs_load(
    winner: CandidateEvaluation,
    n_samples: int,
    seed: int,
) -> go.Figure:
    sample_count = min(n_samples, 20_000)
    pf_mc, R, S = monte_carlo_failure_probability(
        mu_R_MPa=winner.reliability.mu_R_MPa,
        sigma_R_MPa=winner.reliability.sigma_R_MPa,
        mu_S_MPa=winner.reliability.mu_S_MPa,
        sigma_S_MPa=winner.reliability.sigma_S_MPa,
        n_samples=sample_count,
        seed=seed,
        return_samples=True,
    )
    fig = go.Figure()
    if R is not None and S is not None:
        fig.add_trace(
            go.Histogram(
                x=R,
                name=f"Strength R (mu={winner.reliability.mu_R_MPa:.1f} MPa)",
                opacity=0.65,
                nbinsx=55,
                marker_color="#16a34a",
            )
        )
        fig.add_trace(
            go.Histogram(
                x=S,
                name=f"Load Stress S (mu={winner.reliability.mu_S_MPa:.1f} MPa)",
                opacity=0.65,
                nbinsx=55,
                marker_color="#dc2626",
            )
        )
    beta_str = "inf" if np.isinf(winner.reliability.beta) else f"{winner.reliability.beta:.2f}"
    fig.update_layout(
        barmode="overlay",
        title=(
            f"Winner Strength vs. Load Stress — {winner.material.name} "
            f"(beta={beta_str}, Pf_MC={pf_mc:.4f})"
        ),
        xaxis_title="Stress / Strength (MPa)",
        yaxis_title="Monte Carlo Count",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        height=390,
        margin=dict(l=40, r=20, t=60, b=40),
    )
    return fig


def main() -> None:
    materials = load_materials()
    rules = load_critic_rules()
    material_names = [m.name for m in materials]

    # Header & mandatory disclaimer
    st.title("⚔️ MatDuel: Adversarial Material & Joining Pre-Screener")
    st.markdown(
        f'<div class="disclaimer-banner">⚠️ {config.DISCLAIMER_TEXT} '
        "Values marked PLACEHOLDER in data files must be replaced with cited supplier/OEM data.</div>",
        unsafe_allow_html=True,
    )

    # Initialize session state from default preset (Battery Tray)
    if "active_preset" not in st.session_state:
        st.session_state["active_preset"] = "Battery Tray"
        _apply_preset_to_state("Battery Tray")

    # ------------------------------------------------------------------
    # Sidebar inputs
    # ------------------------------------------------------------------
    with st.sidebar:
        st.header("Part Specification")
        preset_choice = st.selectbox(
            "Part type",
            options=list(config.PART_PRESETS.keys()),
            index=list(config.PART_PRESETS.keys()).index(st.session_state["active_preset"]),
        )
        if preset_choice != st.session_state["active_preset"]:
            st.session_state["active_preset"] = preset_choice
            _apply_preset_to_state(preset_choice)
            st.rerun()

        st.caption(config.PART_PRESETS[preset_choice].description)

        col_g1, col_g2 = st.columns(2)
        with col_g1:
            width_m = st.number_input("Width b (m)", min_value=0.02, max_value=5.0, step=0.05, key="width_m")
            stiffness = st.number_input(
                "Stiffness S (N/m)", min_value=100.0, max_value=1_000_000.0, step=1000.0, key="stiffness_n_per_m"
            )
        with col_g2:
            length_m = st.number_input("Length L (m)", min_value=0.05, max_value=5.0, step=0.05, key="length_m")
            load_n = st.number_input("Load F (N)", min_value=0.0, max_value=200_000.0, step=100.0, key="load_n")

        col_c1, col_c2 = st.columns(2)
        with col_c1:
            max_mass_kg = st.number_input("Max mass (kg)", min_value=0.1, max_value=500.0, step=1.0, key="max_mass_kg")
        with col_c2:
            max_cost_inr = st.number_input(
                "Max cost (INR)", min_value=100.0, max_value=500_000.0, step=500.0, key="max_cost_inr"
            )

        annual_volume = int(
            st.number_input("Annual volume", min_value=100, max_value=2_000_000, step=5_000, key="annual_volume")
        )
        joined_to = st.selectbox(
            "Joined-to material",
            options=material_names,
            index=material_names.index(st.session_state["joined_to"])
            if st.session_state["joined_to"] in material_names
            else 0,
            key="joined_to",
        )

        st.divider()
        st.header("Scoring Weights")
        w_weight_raw = st.slider("Weight (mass)", 0.0, 1.0, config.DEFAULT_WEIGHTS["weight"], 0.05)
        w_cost_raw = st.slider("Cost", 0.0, 1.0, config.DEFAULT_WEIGHTS["cost"], 0.05)
        w_jr_raw = st.slider("Joining / Repair", 0.0, 1.0, config.DEFAULT_WEIGHTS["joining_repair"], 0.05)
        weights = normalize_weights(
            {"weight": w_weight_raw, "cost": w_cost_raw, "joining_repair": w_jr_raw}
        )
        st.caption(
            f"Normalized (sum = 1.00): "
            f"**Weight {weights['weight']:.2f}** · **Cost {weights['cost']:.2f}** · **Join/Repair {weights['joining_repair']:.2f}**"
        )

        st.divider()
        st.header("Simulation Settings")
        mc_runs = int(
            st.number_input(
                "Monte Carlo runs",
                min_value=config.MIN_MC_RUNS,
                max_value=config.MAX_MC_RUNS,
                value=config.DEFAULT_MC_RUNS,
                step=1000,
            )
        )
        seed = int(st.number_input("Random seed (reproducible)", min_value=0, max_value=999_999, value=config.DEFAULT_SEED))
        single_agent_only = st.toggle("Single-agent baseline (no Critic loop)", value=False)
        use_llm = st.toggle("LLM prose mode (OpenAI-compatible)", value=False)
        if use_llm:
            st.caption(f"Reads `{config.DEFAULT_LLM_ENV_VAR}` from environment; falls back offline if unset.")

    spec = PartSpec(
        part_type=preset_choice,
        width_m=float(width_m),
        length_m=float(length_m),
        stiffness_n_per_m=float(stiffness),
        load_n=float(load_n),
        max_mass_kg=float(max_mass_kg),
        max_cost_inr=float(max_cost_inr),
        annual_volume=annual_volume,
        joined_to=joined_to,
    )

    battle = run_battle(
        materials=materials,
        spec=spec,
        rules=rules,
        weights=weights,
        use_critic=not single_agent_only,
        mc_runs=mc_runs,
        seed=seed,
        use_llm=use_llm,
    )
    baseline_battle = None
    if not single_agent_only:
        baseline_battle = run_battle(
            materials=materials,
            spec=spec,
            rules=rules,
            weights=weights,
            use_critic=False,
            mc_runs=min(mc_runs, 2000),
            seed=seed,
            use_llm=False,
        )

    df = evaluations_to_dataframe(battle.final_evaluations)
    winner = battle.winner

    # ------------------------------------------------------------------
    # Top KPI row
    # ------------------------------------------------------------------
    kpi1, kpi2, kpi3, kpi4, kpi5 = st.columns(5)
    if winner is not None:
        beta_disp = "inf" if np.isinf(winner.reliability.beta) else f"{winner.reliability.beta:.2f}"
        kpi1.metric("Recommended Material", winner.material.name, f"Join: {winner.join_method}")
        kpi2.metric("Mass", f"{winner.physics.mass_kg:.2f} kg", f"t = {winner.physics.thickness_m*1000:.2f} mm")
        kpi3.metric("Total Cost", f"INR {winner.cost.total_cost_inr:,.0f}", f"Ashby {winner.physics.ashby_index:.1f}")
        kpi4.metric("Reliability / Survival", f"β = {beta_disp}", f"Surv = {winner.critic.survival:.3f}")
        kpi5.metric("Confidence P(best)", f"{winner.p_best*100:.1f}%", f"{mc_runs:,} MC runs")
    else:
        kpi1.metric("Recommended Material", "None", "All rejected")
        kpi2.metric("Mass Limit", f"{spec.max_mass_kg:.1f} kg")
        kpi3.metric("Cost Limit", f"INR {spec.max_cost_inr:,.0f}")
        kpi4.metric("Status", "Infeasible")
        kpi5.metric("Rounds", len(battle.rounds))

    mode_info = (
        f"**Mode:** {'Two-agent (Proposer vs Critic)' if battle.use_critic else 'Single-agent baseline (No Critic)'} · "
        f"**Text engine:** {battle.llm_status} · **Judge:** {battle.stopped_reason}"
    )
    if baseline_battle and baseline_battle.winner and winner:
        if baseline_battle.winner.material.name != winner.material.name:
            mode_info += (
                f" · ⚡ **Critic flipped winner:** baseline picked "
                f"`{baseline_battle.winner.material.name}` → two-agent picked `{winner.material.name}`"
            )
        else:
            mode_info += (
                f" · Baseline also picked `{baseline_battle.winner.material.name}` "
                f"(mitigations added: {len(winner.applied_mitigations)})"
            )
    st.info(mode_info)

    # ------------------------------------------------------------------
    # Split-screen battle view
    # ------------------------------------------------------------------
    st.subheader("Adversarial Battle Log")
    if battle.rounds:
        head_l, head_r = st.columns(2)
        head_l.markdown("### 🟦 Proposer Agent")
        head_r.markdown("### 🟥 Critic Agent")

        for r in battle.rounds:
            col_l, col_r = st.columns(2)
            with col_l:
                st.markdown(
                    f'<div class="agent-card-proposer"><strong>Round {r.round_num} — {r.proposer_message.leader_name}</strong>'
                    f'<br>{r.proposer_message.text}</div>',
                    unsafe_allow_html=True,
                )
            with col_r:
                st.markdown(
                    f'<div class="agent-card-critic"><strong>Round {r.round_num} — Rule Audit</strong>'
                    f'<br>{r.critic_message.text}</div>',
                    unsafe_allow_html=True,
                )

            if r.leader is not None:
                bar1, bar2, bar3 = st.columns(3)
                bar1.caption(f"Weight score (norm): {r.leader.norm_mass:.2f}")
                bar1.progress(float(np.clip(r.leader.norm_mass, 0.0, 1.0)))
                bar2.caption(f"Cost score (norm): {r.leader.norm_cost:.2f}")
                bar2.progress(float(np.clip(r.leader.norm_cost, 0.0, 1.0)))
                risk_health = float(np.clip(r.leader.reliability.reliability * r.leader.critic.survival, 0.0, 1.0))
                bar3.caption(f"Safety/Risk score (Rel × Surv): {risk_health:.2f}")
                bar3.progress(risk_health)

            if r.mitigation_action:
                st.markdown(
                    f'<div class="judge-banner">⚖️ <strong>Judge mitigation step:</strong> {r.mitigation_action}</div>',
                    unsafe_allow_html=True,
                )
            if r.stopped_reason:
                st.markdown(
                    f'<div class="judge-banner">🏁 <strong>Judge verdict:</strong> {r.stopped_reason}</div>',
                    unsafe_allow_html=True,
                )

    # ------------------------------------------------------------------
    # Ranked shortlist table
    # ------------------------------------------------------------------
    st.subheader("Final Ranked Shortlist")
    display_cols = [
        "Rank",
        "Material",
        "Verdict",
        "Mass (kg)",
        "Total Cost (INR)",
        "Beta",
        "Pf (Analytical)",
        "Pf (MC)",
        "Surv",
        "Final Score",
        "P(best)",
        "Main Risk",
        "Join Method",
    ]
    st.dataframe(
        df[display_cols].style.format(
            {
                "Mass (kg)": "{:.2f}",
                "Total Cost (INR)": "{:,.0f}",
                "Pf (Analytical)": "{:.3e}",
                "Pf (MC)": "{:.4f}",
                "Surv": "{:.3f}",
                "Final Score": "{:.4f}",
                "P(best)": "{:.1%}",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )

    # ------------------------------------------------------------------
    # Charts
    # ------------------------------------------------------------------
    st.subheader("Trade-Off & Uncertainty Analysis")
    chart_c1, chart_c2 = st.columns(2)
    with chart_c1:
        st.plotly_chart(_plot_mass_vs_cost(battle.final_evaluations, spec), use_container_width=True)
    with chart_c2:
        st.plotly_chart(_plot_p_best(battle.final_evaluations), use_container_width=True)

    if winner is not None:
        st.plotly_chart(
            _plot_strength_vs_load(winner, n_samples=mc_runs, seed=seed),
            use_container_width=True,
        )

    # ------------------------------------------------------------------
    # Why not the others
    # ------------------------------------------------------------------
    st.subheader("Why Not the Others?")
    winner_name = winner.material.name if winner else None
    others = [e for e in battle.final_evaluations if e.material.name != winner_name]
    for ev in others:
        if ev.status == "rejected":
            st.markdown(
                f'<div class="why-card"><strong>❌ {ev.material.name} — Rejected</strong><br>'
                f"{ev.rejection_reason}. Main risk: {ev.critic.main_risk}.</div>",
                unsafe_allow_html=True,
            )
        else:
            gap = (winner.final_score - ev.final_score) if winner else 0.0
            st.markdown(
                f'<div class="why-card"><strong>⚪ {ev.material.name} — Eligible Runner-Up</strong> '
                f"(Score {ev.final_score:.4f}, gap {gap:+.4f}, P(best) {ev.p_best*100:.1f}%)<br>"
                f"Mass {ev.physics.mass_kg:.2f} kg | Cost INR {ev.cost.total_cost_inr:,.0f} | "
                f"Surv {ev.critic.survival:.3f} | Main risk: {ev.critic.main_risk}</div>",
                unsafe_allow_html=True,
            )

    # ------------------------------------------------------------------
    # Downloads
    # ------------------------------------------------------------------
    st.subheader("Export Results")
    dl1, dl2 = st.columns(2)
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    md_report = _build_markdown_report(
        spec=spec,
        weights=weights,
        battle=battle,
        df=df,
        baseline_winner_name=(
            baseline_battle.winner.material.name
            if baseline_battle and baseline_battle.winner
            else None
        ),
    )
    with dl1:
        st.download_button(
            label="📥 Download Results CSV",
            data=csv_bytes,
            file_name=f"matduel_{spec.part_type.lower().replace(' ', '_')}_results.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with dl2:
        st.download_button(
            label="📄 Download One-Page Markdown Report",
            data=md_report.encode("utf-8"),
            file_name=f"matduel_{spec.part_type.lower().replace(' ', '_')}_report.md",
            mime="text/markdown",
            use_container_width=True,
        )


if __name__ == "__main__":
    main()
