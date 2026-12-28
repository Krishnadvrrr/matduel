"""MatDuel — Streamlit UI for two-agent adversarial automotive material screening.

Run with:
    streamlit run app.py
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import config
from core.agents import run_matduel
from core.critic_rules import load_critic_rules
from core.materials import get_material_by_name, load_materials
from core.report import results_to_csv, results_to_markdown
from core.scoring import PartSpec, normalize_weights


def main() -> None:
    st.set_page_config(
        page_title="MatDuel — Adversarial Material Screening",
        layout="wide",
    )

    materials = load_materials()
    rules = load_critic_rules()
    material_names = [m.name for m in materials]

    # Header & mandatory safety disclaimer
    st.title("MatDuel: Adversarial Material & Joining Screening")
    st.warning(config.DISCLAIMER_TEXT)

    # Sidebar inputs
    st.sidebar.header("Part Specification")
    part_type = st.sidebar.selectbox(
        "Part type",
        options=list(config.PART_PRESETS.keys()),
        index=0,
    )
    preset = config.PART_PRESETS[part_type]

    b_m = st.sidebar.number_input("Panel width b (m)", min_value=0.05, max_value=5.0, value=preset.b_m, step=0.05)
    L_m = st.sidebar.number_input("Panel length L (m)", min_value=0.05, max_value=5.0, value=preset.L_m, step=0.05)
    stiffness_N_m = st.sidebar.number_input(
        "Required bending stiffness S (N/m)",
        min_value=100.0,
        max_value=500_000.0,
        value=preset.stiffness_N_m,
        step=500.0,
    )
    load_F_N = st.sidebar.number_input(
        "Applied central load F (N)",
        min_value=0.0,
        max_value=50_000.0,
        value=preset.load_F_N,
        step=50.0,
    )
    max_mass_kg = st.sidebar.number_input(
        "Max mass (kg)",
        min_value=0.5,
        max_value=500.0,
        value=preset.max_mass_kg,
        step=1.0,
    )
    max_cost_inr = st.sidebar.number_input(
        "Max cost (INR)",
        min_value=500.0,
        max_value=500_000.0,
        value=preset.max_cost_inr,
        step=500.0,
    )
    annual_volume = int(
        st.sidebar.number_input(
            "Annual volume (parts/yr)",
            min_value=100,
            max_value=1_000_000,
            value=preset.annual_volume,
            step=5_000,
        )
    )
    joined_to_idx = material_names.index(preset.joined_to) if preset.joined_to in material_names else 0
    joined_to_name = st.sidebar.selectbox("Joined-to material", options=material_names, index=joined_to_idx)

    st.sidebar.subheader("Scoring Weights (auto-normalized to 1.0)")
    raw_w_weight = st.sidebar.slider("Weight priority", 0.0, 1.0, preset.w_weight, 0.05)
    raw_w_cost = st.sidebar.slider("Cost priority", 0.0, 1.0, preset.w_cost, 0.05)
    raw_w_repair = st.sidebar.slider("Joining / repair priority", 0.0, 1.0, preset.w_repair, 0.05)
    w_w, w_c, w_r = normalize_weights(raw_w_weight, raw_w_cost, raw_w_repair)
    st.sidebar.caption(f"Normalized: weight={w_w:.2f}, cost={w_c:.2f}, repair={w_r:.2f}")

    st.sidebar.subheader("Simulation Controls")
    n_mc_runs = int(
        st.sidebar.number_input(
            "Monte Carlo runs",
            min_value=500,
            max_value=50_000,
            value=config.DEFAULT_MC_RUNS,
            step=1_000,
        )
    )
    seed = int(st.sidebar.number_input("Random seed", min_value=0, max_value=999_999, value=config.DEFAULT_RANDOM_SEED, step=1))
    baseline_only = st.sidebar.toggle("Single-agent baseline (no critic loop)", value=False)
    llm_mode = st.sidebar.toggle("Optional LLM prose rewrite (uses OPENAI_API_KEY)", value=False)

    spec = PartSpec(
        part_type=part_type,
        b_m=b_m,
        L_m=L_m,
        stiffness_N_m=stiffness_N_m,
        load_F_N=load_F_N,
        max_mass_kg=max_mass_kg,
        max_cost_inr=max_cost_inr,
        annual_volume=annual_volume,
        joined_to=joined_to_name,
        w_weight=w_w,
        w_cost=w_c,
        w_repair=w_r,
    )
    joined_to_mat = get_material_by_name(materials, joined_to_name)

    output = run_matduel(
        materials=materials,
        joined_to=joined_to_mat,
        rules=rules,
        spec=spec,
        use_critic=not baseline_only,
        n_mc_runs=n_mc_runs,
        seed=seed,
        llm_mode=llm_mode,
    )

    # Top summary metrics
    c1, c2, c3, c4 = st.columns(4)
    winner = output.winner
    c1.metric("Recommended Material", winner.material.name if winner else "None")
    c2.metric("Final Score", f"{winner.score:.3f}" if winner else "0.000")
    c3.metric("P(best) Confidence", f"{winner.p_best * 100:.1f}%" if winner else "0.0%")
    c4.metric("Survival Factor (Surv)", f"{winner.surv:.3f}" if winner else "0.000")
    st.caption(output.stop_reason)

    # Split-screen adversarial battle view
    st.subheader("Adversarial Battle Log")
    if winner:
        b1, b2, b3 = st.columns(3)
        b1.write(f"Weight score: `{winner.n_mass:.2f}`")
        b1.progress(min(max(winner.n_mass, 0.0), 1.0))
        b2.write(f"Cost score: `{winner.n_cost:.2f}`")
        b2.progress(min(max(winner.n_cost, 0.0), 1.0))
        b3.write(f"Risk survival: `{winner.surv:.2f}`")
        b3.progress(min(max(winner.surv, 0.0), 1.0))

    left_col, right_col = st.columns(2)
    with left_col:
        st.markdown("### Proposer")
        for msg in output.transcript:
            if msg.speaker == "Proposer":
                with st.chat_message("assistant"):
                    st.markdown(f"**Round {msg.round_num} — {msg.headline}**")
                    st.write(msg.message)
                    st.caption(f"Evidence: {msg.evidence}")
            elif msg.speaker == "Judge":
                with st.chat_message("user"):
                    st.markdown(f"**Judge (Round {msg.round_num}) — {msg.headline}**")
                    st.write(msg.message)
    with right_col:
        st.markdown("### Critic")
        critic_msgs = [m for m in output.transcript if m.speaker == "Critic"]
        if not critic_msgs:
            st.info("No active Critic challenge issued in this run.")
        for msg in critic_msgs:
            with st.chat_message("user"):
                st.markdown(f"**Round {msg.round_num} — {msg.headline}**")
                st.write(msg.message)
                st.caption(f"Evidence: {msg.evidence}")

    # Ranked shortlist table
    st.subheader("Final Ranked Shortlist")
    rows = []
    for idx, e in enumerate(output.evaluations, start=1):
        rows.append(
            {
                "Rank": idx,
                "Material": e.material.name,
                "t (mm)": round(e.physics.thickness_m * 1000, 2),
                "Mass (kg)": round(e.physics.mass_kg, 2),
                "Cost (INR)": round(e.cost.total_cost_inr, 0),
                "Ashby": round(e.physics.ashby_index, 1),
                "beta": "inf" if e.reliability.beta == float("inf") else round(e.reliability.beta, 2),
                "Pf (FORM)": f"{e.reliability.pf_analytical:.2e}",
                "Pf (MC)": f"{e.reliability.pf_mc:.2e}",
                "Surv": round(e.surv, 3),
                "Score": round(e.score, 3),
                "P(best)": f"{e.p_best * 100:.1f}%",
                "Main Risk": e.main_risk,
                "Verdict": e.verdict,
            }
        )
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    # Charts
    st.subheader("Trade-off & Uncertainty Charts")
    ch1, ch2 = st.columns(2)
    with ch1:
        scatter_df = pd.DataFrame(
            [
                {
                    "Material": e.material.name,
                    "Mass (kg)": e.physics.mass_kg,
                    "Cost (INR)": e.cost.total_cost_inr,
                    "Pareto": "Pareto Front" if e.is_pareto else "Dominated",
                    "Verdict": e.verdict,
                }
                for e in output.evaluations
            ]
        )
        fig_scatter = px.scatter(
            scatter_df,
            x="Mass (kg)",
            y="Cost (INR)",
            color="Pareto",
            symbol="Verdict",
            text="Material",
            title="Mass vs Cost with Pareto Front",
        )
        pareto_pts = scatter_df[scatter_df["Pareto"] == "Pareto Front"].sort_values("Mass (kg)")
        fig_scatter.add_trace(
            go.Scatter(
                x=pareto_pts["Mass (kg)"],
                y=pareto_pts["Cost (INR)"],
                mode="lines",
                name="Pareto Frontier",
                line={"dash": "dash", "color": "#1d4ed8"},
            )
        )
        fig_scatter.update_traces(textposition="top center", selector={"mode": "markers+text"})
        st.plotly_chart(fig_scatter, use_container_width=True)

    with ch2:
        pbest_df = pd.DataFrame(
            [
                {"Material": e.material.name, "P(best) %": e.p_best * 100.0, "Verdict": e.verdict}
                for e in output.evaluations
            ]
        )
        fig_bar = px.bar(
            pbest_df,
            x="Material",
            y="P(best) %",
            color="Verdict",
            title=f"Dirichlet + Uncertainty P(best) ({n_mc_runs:,} runs)",
        )
        st.plotly_chart(fig_bar, use_container_width=True)

    if winner and output.mc_confidence.winner_strength_samples_MPa:
        fig_hist = go.Figure()
        fig_hist.add_trace(
            go.Histogram(
                x=output.mc_confidence.winner_strength_samples_MPa,
                name="Strength R (MPa)",
                opacity=0.65,
                marker_color="#047857",
            )
        )
        fig_hist.add_trace(
            go.Histogram(
                x=output.mc_confidence.winner_load_samples_MPa,
                name="Applied Stress S (MPa)",
                opacity=0.65,
                marker_color="#be123c",
            )
        )
        fig_hist.update_layout(
            barmode="overlay",
            title=f"Monte Carlo Strength vs Load — {winner.material.name}",
            xaxis_title="Stress / Strength (MPa)",
            yaxis_title="Count",
        )
        st.plotly_chart(fig_hist, use_container_width=True)

    # Why not the others
    st.subheader("Why Not the Others")
    for item in output.why_not_others:
        st.markdown(f"- **{item['material']}** ({item['verdict']}): {item['reason']}")

    # Export buttons
    st.subheader("Export Results")
    dl1, dl2 = st.columns(2)
    dl1.download_button(
        label="Download Results CSV",
        data=results_to_csv(output),
        file_name=f"matduel_{part_type.replace(' ', '_')}.csv",
        mime="text/csv",
    )
    dl2.download_button(
        label="Download Markdown Report",
        data=results_to_markdown(output),
        file_name=f"matduel_{part_type.replace(' ', '_')}.md",
        mime="text/markdown",
    )


if __name__ == "__main__":
    main()
