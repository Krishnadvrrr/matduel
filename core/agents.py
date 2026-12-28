"""Two-agent adversarial simulation: Proposer, Critic, and deterministic Judge.

- **Proposer**: Picks top feasible candidate, explains its physics/cost rationale,
  and responds to a Critic flaw challenge by applying a targeted mitigation
  (reducing ``p_k`` and adding cost), then triggers deterministic re-scoring.
- **Critic**: Evaluates every active flaw rule on the current leader, selects the
  single most damaging unmitigated flaw, and cites exact computed evidence.
- **Judge**: Deterministic controller (not an LLM). Runs up to ``MAX_DEBATE_ROUNDS``
  (default 3) and halts early when the leader survives (``Surv >= 0.80``), when
  no unmitigated flaws remain, or when all candidates are rejected.

Optional LLM mode (OpenAI-compatible client, API key from env var) ONLY rewrites
explanation prose and never alters any computed numerical value.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

import config
from core.critic_rules import CriticRule, TriggeredFlaw
from core.materials import Material
from core.montecarlo import MonteCarloConfidence, run_confidence_simulation
from core.scoring import CandidateEvaluation, PartSpec, evaluate_all_candidates


@dataclass
class BattleMessage:
    """One turn in the Proposer / Critic / Judge transcript."""

    round_num: int
    speaker: str  # "Proposer" | "Critic" | "Judge"
    target_material: str
    headline: str
    message: str
    evidence: str
    score_after: float
    surv_after: float
    weight_score: float
    cost_score: float
    risk_score: float
    mitigation_applied: Optional[str] = None


@dataclass
class SimulationOutput:
    """Complete output of a MatDuel run (single-agent or two-agent)."""

    spec: PartSpec
    use_critic: bool
    llm_mode_used: bool
    rounds_completed: int
    stop_reason: str
    evaluations: List[CandidateEvaluation]
    transcript: List[BattleMessage]
    mc_confidence: MonteCarloConfidence
    winner: Optional[CandidateEvaluation]
    why_not_others: List[Dict[str, str]] = field(default_factory=list)


def _rewrite_with_llm(text: str, role: str, api_key: str, model: str, base_url: str) -> str:
    """Optionally polish explanation prose with an OpenAI-compatible LLM.

    Falls back silently to the original rule-based text if the SDK or call fails.
    Numbers are strictly preserved via instruction and caller never mutates metrics.
    """
    try:
        from openai import OpenAI  # type: ignore

        client = OpenAI(api_key=api_key, base_url=base_url)
        resp = client.chat.completions.create(
            model=model,
            temperature=0.2,
            max_tokens=160,
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"You are the {role} agent in MatDuel, an automotive materials screening tool. "
                        "Rewrite the supplied engineering statement concisely in 2 sentences. "
                        "Preserve EVERY number, unit, rule ID, and material name verbatim. Do not add claims."
                    ),
                },
                {"role": "user", "content": text},
            ],
        )
        content = resp.choices[0].message.content
        return content.strip() if content else text
    except Exception:
        return text


def _pick_leader(evals: List[CandidateEvaluation]) -> Optional[CandidateEvaluation]:
    for e in evals:
        if not e.rejected:
            return e
    return None


def _pick_most_damaging_flaw(leader: CandidateEvaluation) -> Optional[TriggeredFlaw]:
    candidates = [
        f
        for f in leader.flaws
        if not f.mitigated and f.effective_p_k >= config.MIN_FLAW_PROB_TO_ATTACK
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda f: f.effective_p_k)


def _build_why_not_others(evals: List[CandidateEvaluation], winner: Optional[CandidateEvaluation]) -> List[Dict[str, str]]:
    notes: List[Dict[str, str]] = []
    for e in evals:
        if winner is not None and e.material.name == winner.material.name:
            continue
        if e.rejected:
            reason = "; ".join(e.rejection_reasons)
        elif winner is not None:
            score_gap = winner.score - e.score
            reason = (
                f"Feasible but scored {score_gap:.3f} lower than {winner.material.name} "
                f"(Score {e.score:.3f} vs {winner.score:.3f}; primary risk: {e.main_risk})."
            )
        else:
            reason = "No feasible winner found."
        notes.append(
            {
                "material": e.material.name,
                "verdict": e.verdict,
                "reason": reason,
                "main_risk": e.main_risk,
            }
        )
    return notes


def run_matduel(
    materials: List[Material],
    joined_to: Material,
    rules: List[CriticRule],
    spec: PartSpec,
    use_critic: bool = True,
    n_mc_runs: int | None = None,
    seed: int | None = None,
    llm_mode: bool = False,
) -> SimulationOutput:
    """Execute the deterministic MatDuel simulation and adversarial judge loop."""
    eff_runs = config.DEFAULT_MC_RUNS if n_mc_runs is None else int(n_mc_runs)
    eff_seed = config.DEFAULT_RANDOM_SEED if seed is None else int(seed)
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    use_llm = bool(llm_mode and api_key)
    llm_model = os.getenv("OPENAI_MODEL", config.DEFAULT_LLM_MODEL)
    llm_base = os.getenv("OPENAI_BASE_URL", config.DEFAULT_LLM_BASE_URL)

    def maybe_polish(text: str, role: str) -> str:
        if use_llm:
            return _rewrite_with_llm(text, role, api_key, llm_model, llm_base)
        return text

    mitigations: Dict[str, Set[str]] = {}
    transcript: List[BattleMessage] = []

    # Initial scoring pass
    evals = evaluate_all_candidates(
        materials=materials,
        joined_to=joined_to,
        rules=rules,
        spec=spec,
        mitigations_by_material=mitigations,
        use_critic=use_critic,
        n_mc_samples=min(eff_runs, 2000),
        seed=eff_seed,
    )

    leader = _pick_leader(evals)
    if leader is None:
        mc = run_confidence_simulation(evals, spec, n_runs=eff_runs, seed=eff_seed, use_critic=use_critic)
        transcript.append(
            BattleMessage(
                round_num=1,
                speaker="Judge",
                target_material="None",
                headline="All candidates rejected",
                message=(
                    f"Every candidate violated mass (<= {spec.max_mass_kg:.1f} kg) or cost "
                    f"(<= INR {spec.max_cost_inr:,.0f}) constraints. Relax spec limits and re-run."
                ),
                evidence=f"0 / {len(evals)} feasible candidates",
                score_after=0.0,
                surv_after=0.0,
                weight_score=0.0,
                cost_score=0.0,
                risk_score=0.0,
            )
        )
        return SimulationOutput(
            spec=spec,
            use_critic=use_critic,
            llm_mode_used=use_llm,
            rounds_completed=0,
            stop_reason="All candidates rejected by mass or cost constraints.",
            evaluations=evals,
            transcript=transcript,
            mc_confidence=mc,
            winner=None,
            why_not_others=_build_why_not_others(evals, None),
        )

    # Single-agent baseline: skip critic & mitigation loop
    if not use_critic:
        base_msg = (
            f"Proposer selects {leader.material.name} for the {spec.part_type} joined to {joined_to.name}. "
            f"Mass is {leader.physics.mass_kg:.2f} kg (t={leader.physics.thickness_m*1000:.2f} mm), "
            f"total cost is INR {leader.cost.total_cost_inr:,.0f}, beta={leader.reliability.beta:.2f}, "
            f"and Score={leader.score:.3f} (no critic penalty applied)."
        )
        transcript.append(
            BattleMessage(
                round_num=1,
                speaker="Proposer",
                target_material=leader.material.name,
                headline=f"Baseline proposal: {leader.material.name}",
                message=maybe_polish(base_msg, "Proposer"),
                evidence=f"Rel={leader.reliability.reliability:.4f}, Ashby={leader.physics.ashby_index:.1f}, Surv=1.00 (critic disabled)",
                score_after=leader.score,
                surv_after=1.0,
                weight_score=leader.n_mass,
                cost_score=leader.n_cost,
                risk_score=1.0,
            )
        )
        mc = run_confidence_simulation(evals, spec, n_runs=eff_runs, seed=eff_seed, use_critic=False)
        for e in evals:
            e.p_best = mc.p_best_by_material.get(e.material.name, 0.0)
        return SimulationOutput(
            spec=spec,
            use_critic=False,
            llm_mode_used=use_llm,
            rounds_completed=1,
            stop_reason="Single-agent baseline complete (critic loop disabled).",
            evaluations=evals,
            transcript=transcript,
            mc_confidence=mc,
            winner=leader,
            why_not_others=_build_why_not_others(evals, leader),
        )

    # Two-agent adversarial loop controlled by deterministic Judge
    rounds_completed = 0
    stop_reason = f"Reached maximum debate rounds ({config.MAX_DEBATE_ROUNDS})."

    # Compute unpenalized baseline so the Proposer opens with the naive best pick
    # (exposing why a single-agent recommender misses critical joining/corrosion flaws)
    baseline_evals = evaluate_all_candidates(
        materials=materials,
        joined_to=joined_to,
        rules=rules,
        spec=spec,
        mitigations_by_material={},
        use_critic=False,
        n_mc_samples=min(eff_runs, 2000),
        seed=eff_seed,
    )
    opening_pick_name = (_pick_leader(baseline_evals) or leader).material.name

    for rnd in range(1, config.MAX_DEBATE_ROUNDS + 1):
        rounds_completed = rnd
        leader = _pick_leader(evals)
        if leader is None:
            stop_reason = "All candidates rejected after mitigation cost updates."
            break

        # On Round 1, spotlight the Proposer's naive opening choice before critique
        target = (
            next((e for e in evals if e.material.name == opening_pick_name and not e.rejected), leader)
            if rnd == 1
            else leader
        )

        # Proposer opening rationale on Round 1
        if rnd == 1:
            base_target = next(
                (e for e in baseline_evals if e.material.name == target.material.name),
                target,
            )
            prop_msg = (
                f"Proposer leads with {target.material.name} for the {spec.part_type} joined to {joined_to.name}. "
                f"Required thickness is {target.physics.thickness_m*1000:.2f} mm, mass {target.physics.mass_kg:.2f} kg, "
                f"cost INR {target.cost.total_cost_inr:,.0f}, analytical beta={target.reliability.beta:.2f} "
                f"(Rel={target.reliability.reliability:.4f}), baseline Score={base_target.score:.3f} (Surv={target.surv:.3f} after rules)."
            )
            transcript.append(
                BattleMessage(
                    round_num=rnd,
                    speaker="Proposer",
                    target_material=target.material.name,
                    headline=f"Opening proposal: {target.material.name}",
                    message=maybe_polish(prop_msg, "Proposer"),
                    evidence=f"BaseScore={base_target.score:.3f}, Score={target.score:.3f}, Ashby={target.physics.ashby_index:.1f}, Pf={target.reliability.pf_analytical:.4e}",
                    score_after=target.score,
                    surv_after=target.surv,
                    weight_score=target.n_mass,
                    cost_score=target.n_cost,
                    risk_score=target.surv,
                )
            )

        # Judge check before critique
        if target.surv >= config.SURVIVAL_THRESHOLD:
            stop_reason = (
                f"Judge stopped at Round {rnd}: {target.material.name} passed survival threshold "
                f"(Surv {target.surv:.3f} >= {config.SURVIVAL_THRESHOLD:.2f})."
            )
            transcript.append(
                BattleMessage(
                    round_num=rnd,
                    speaker="Judge",
                    target_material=target.material.name,
                    headline=f"Threshold cleared: {target.material.name}",
                    message=stop_reason,
                    evidence=f"Surv={target.surv:.3f} >= {config.SURVIVAL_THRESHOLD:.2f}, Score={target.score:.3f}",
                    score_after=target.score,
                    surv_after=target.surv,
                    weight_score=target.n_mass,
                    cost_score=target.n_cost,
                    risk_score=target.surv,
                )
            )
            break

        # Critic selects the most damaging unmitigated flaw on target
        flaw = _pick_most_damaging_flaw(target)
        if flaw is None:
            stop_reason = (
                f"Judge stopped at Round {rnd}: no unmitigated flaws remain on {target.material.name} "
                f"(Surv={target.surv:.3f})."
            )
            transcript.append(
                BattleMessage(
                    round_num=rnd,
                    speaker="Judge",
                    target_material=target.material.name,
                    headline=f"No further flaws on {target.material.name}",
                    message=stop_reason,
                    evidence=f"Surv={target.surv:.3f}, Score={target.score:.3f}",
                    score_after=target.score,
                    surv_after=target.surv,
                    weight_score=target.n_mass,
                    cost_score=target.n_cost,
                    risk_score=target.surv,
                )
            )
            break

        critic_msg = (
            f"Challenge against {target.material.name}: {flaw.title} adds failure probability "
            f"p_k={flaw.effective_p_k:.3f}, pulling survival down to Surv={target.surv:.3f}. "
            f"{flaw.explanation} Evidence: {flaw.evidence}."
        )
        transcript.append(
            BattleMessage(
                round_num=rnd,
                speaker="Critic",
                target_material=target.material.name,
                headline=f"Attack: {flaw.title}",
                message=maybe_polish(critic_msg, "Critic"),
                evidence=f"Rule={flaw.id}, p_k={flaw.effective_p_k:.3f}, {flaw.evidence}",
                score_after=target.score,
                surv_after=target.surv,
                weight_score=target.n_mass,
                cost_score=target.n_cost,
                risk_score=target.surv,
            )
        )

        # Proposer responds with targeted mitigation and re-scores
        prev_score = target.score
        prev_surv = target.surv
        prev_cost = target.cost.total_cost_inr
        mitigations.setdefault(target.material.name, set()).add(flaw.id)

        evals = evaluate_all_candidates(
            materials=materials,
            joined_to=joined_to,
            rules=rules,
            spec=spec,
            mitigations_by_material=mitigations,
            use_critic=True,
            n_mc_samples=min(eff_runs, 2000),
            seed=eff_seed,
        )
        updated_same = next((e for e in evals if e.material.name == target.material.name), target)
        new_leader = _pick_leader(evals)
        lead_change = (
            f"Lead shifts to {new_leader.material.name} (Score {new_leader.score:.3f}, Surv {new_leader.surv:.3f})."
            if new_leader is not None and new_leader.material.name != target.material.name
            else f"{target.material.name} retains the lead."
        )
        new_flaw_p = flaw.base_p_k * flaw.mitigation_p_factor
        rebut_msg = (
            f"Mitigated {flaw.title} on {target.material.name} using {flaw.mitigation_name} "
            f"(+INR {flaw.mitigation_cost_inr:,.0f}). Penalty drops from p_k={flaw.effective_p_k:.3f} to {new_flaw_p:.3f}; "
            f"Surv rises {prev_surv:.3f} -> {updated_same.surv:.3f}, cost INR {prev_cost:,.0f} -> "
            f"INR {updated_same.cost.total_cost_inr:,.0f}, Score {prev_score:.3f} -> {updated_same.score:.3f}. {lead_change}"
        )
        transcript.append(
            BattleMessage(
                round_num=rnd,
                speaker="Proposer",
                target_material=target.material.name,
                headline=f"Mitigation: {flaw.mitigation_name}",
                message=maybe_polish(rebut_msg, "Proposer"),
                evidence=f"+INR {flaw.mitigation_cost_inr:,.0f}, p_k {flaw.effective_p_k:.3f} -> {new_flaw_p:.3f}",
                score_after=updated_same.score,
                surv_after=updated_same.surv,
                weight_score=updated_same.n_mass,
                cost_score=updated_same.n_cost,
                risk_score=updated_same.surv,
                mitigation_applied=flaw.mitigation_name,
            )
        )

    final_winner = _pick_leader(evals)
    mc = run_confidence_simulation(evals, spec, n_runs=eff_runs, seed=eff_seed, use_critic=True)
    for e in evals:
        e.p_best = mc.p_best_by_material.get(e.material.name, 0.0)

    return SimulationOutput(
        spec=spec,
        use_critic=True,
        llm_mode_used=use_llm,
        rounds_completed=rounds_completed,
        stop_reason=stop_reason,
        evaluations=evals,
        transcript=transcript,
        mc_confidence=mc,
        winner=final_winner,
        why_not_others=_build_why_not_others(evals, final_winner),
    )
