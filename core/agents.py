"""Two-agent adversarial simulation: Proposer, Critic, deterministic Judge, and optional LLM rewriter."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional

import config
from core.critic_rules import CriticRule, TriggeredFlaw
from core.gemini_pool import GeminiKeyPool, get_gemini_pool
from core.materials import Material, PartSpec
from core.montecarlo import MonteCarloRankingResult, attach_p_best, run_ranking_monte_carlo
from core.scoring import CandidateEvaluation, MitigationState, evaluate_all_candidates


@dataclass(frozen=True)
class ProposerMessage:
    """Structured argument and optional mitigation produced by the Proposer agent."""

    round_num: int
    leader_name: str
    top_candidates: tuple[str, ...]
    text: str
    mitigation_applied: Optional[str] = None
    mitigation_cost_inr: float = 0.0
    join_method: str = config.DEFAULT_JOIN_METHOD
    source_key: str = "Rule-based"
    model_used: str = ""


@dataclass(frozen=True)
class CriticMessage:
    """Structured flaw challenge produced by the Critic agent."""

    round_num: int
    target_name: str
    challenged_rule_id: Optional[str]
    challenged_rule_name: Optional[str]
    flaw_probability: float
    survival_before: float
    text: str
    evidence: Dict[str, object] = field(default_factory=dict)
    source_key: str = "Rule-based"
    model_used: str = ""


@dataclass(frozen=True)
class RoundRecord:
    """Full snapshot of one Judge-orchestrated Proposer vs Critic round."""

    round_num: int
    evaluations: List[CandidateEvaluation]
    leader: Optional[CandidateEvaluation]
    proposer_message: ProposerMessage
    critic_message: CriticMessage
    mitigation_action: Optional[str]
    stopped_reason: Optional[str] = None


@dataclass(frozen=True)
class BattleResult:
    """Complete outcome of the MatDuel simulation (two-agent or baseline)."""

    rounds: List[RoundRecord]
    final_evaluations: List[CandidateEvaluation]
    mc_result: MonteCarloRankingResult
    winner: Optional[CandidateEvaluation]
    stopped_reason: str
    use_critic: bool
    llm_used: bool
    llm_status: str
    mitigations: Dict[str, MitigationState]


class ExplanationRewriter:
    """Optional Gemini round-robin (or OpenAI-compatible) prose rewriter that guards numbers.

    Prefers the 4-key Gemini round-robin pool (`core.gemini_pool`) whenever
    Gemini API keys are configured. Falls back cleanly to a single
    `OPENAI_API_KEY` if set, or to deterministic offline templates if disabled,
    missing keys, exhausted, or if the LLM alters any numeric token.
    """

    def __init__(
        self,
        enabled: bool = False,
        model: str = config.DEFAULT_LLM_MODEL,
        api_key_env: str = config.DEFAULT_LLM_ENV_VAR,
        base_url_env: str = config.DEFAULT_LLM_BASE_URL_ENV_VAR,
        gemini_pool: Optional[GeminiKeyPool] = None,
    ) -> None:
        self.enabled = enabled
        self.model = model
        self.api_key = os.getenv(api_key_env, "").strip()
        self.base_url = os.getenv(base_url_env, "").strip() or None
        self.used = False
        self.status = "Rule-based (offline)"
        self._client = None
        self._gemini_pool: Optional[GeminiKeyPool] = None
        self.keys_used: List[str] = []

        if self.enabled:
            pool = gemini_pool if gemini_pool is not None else get_gemini_pool()
            if pool.has_keys:
                self._gemini_pool = pool
                snap = pool.status_snapshot()
                self.model = snap["model"]
                self.status = (
                    f"Gemini round-robin ({snap['active_keys']}/{snap['total_keys']} active, {self.model})"
                )
            elif not self.api_key:
                self.status = f"Fallback to rule-based (no Gemini keys or {api_key_env} set)"
            else:
                try:
                    from openai import OpenAI  # type: ignore

                    kwargs: Dict[str, object] = {
                        "api_key": self.api_key,
                        "timeout": config.DEFAULT_LLM_TIMEOUT_S,
                    }
                    if self.base_url:
                        kwargs["base_url"] = self.base_url
                    self._client = OpenAI(**kwargs)
                    self.status = f"LLM enabled ({self.model})"
                except Exception as exc:
                    self._client = None
                    self.status = f"Fallback to rule-based (init error: {exc.__class__.__name__})"

    @staticmethod
    def _extract_numbers(text: str) -> set[str]:
        normalized = text.replace(",", "")
        out: set[str] = set()
        for tok in re.findall(r"\d+(?:\.\d+)?", normalized):
            try:
                out.add(f"{float(tok):.6g}")
            except ValueError:
                out.add(tok)
        return out

    def rewrite_with_meta(
        self, role: str, template_text: str, facts: Dict[str, object]
    ) -> tuple[str, str, str]:
        """Rewrite template prose, returning `(text, source_key_label, model_used)`."""
        if not self.enabled or (self._gemini_pool is None and self._client is None):
            return template_text, "Rule-based", ""

        system_prompt = (
            f"You are the {role} agent in MatDuel, an adversarial automotive material "
            "selection simulation. Speak concisely as a senior materials engineer. "
            "NEVER alter, drop, or invent any number, rule_id, or material name."
        )
        prompt = (
            f"Rewrite the {role} statement below into sharp, persuasive engineering prose "
            "(max 4 sentences). STRICT RULE: Preserve EVERY number, rule_id, and material "
            "name EXACTLY as written in the draft.\n\n"
            f"Verified facts JSON: {json.dumps(facts, default=str)}\n\n"
            f"Draft:\n{template_text}"
        )

        # Preferred path: Gemini round-robin pool with automatic exhaustion failover
        if self._gemini_pool is not None:
            try:
                res = self._gemini_pool.generate(
                    prompt=prompt,
                    role=role,
                    system_prompt=system_prompt,
                    temperature=0.25,
                    max_tokens=260,
                )
                orig_nums = self._extract_numbers(template_text)
                new_nums = self._extract_numbers(res.text)
                if not orig_nums.issubset(new_nums):
                    self.status = (
                        f"Gemini output guarded (numeric mismatch on {res.key_label}); used rule-based text"
                    )
                    return template_text, f"{res.key_label} (guarded)", res.model
                self.used = True
                self.keys_used.append(res.key_label)
                snap = self._gemini_pool.status_snapshot()
                self.status = (
                    f"Gemini round-robin ({snap['active_keys']}/{snap['total_keys']} active, {res.model})"
                )
                return res.text, res.key_label, res.model
            except Exception as exc:
                self.status = f"Fallback to rule-based ({exc})"
                return template_text, "Fallback (rule-based)", ""

        # Secondary path: single OpenAI-compatible client
        try:
            response = self._client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
                max_tokens=240,
            )
            candidate = (response.choices[0].message.content or "").strip()
            if not candidate:
                return template_text, "Rule-based", ""
            orig_nums = self._extract_numbers(template_text)
            new_nums = self._extract_numbers(candidate)
            if not orig_nums.issubset(new_nums):
                self.status = "LLM output rejected (numeric mismatch); used rule-based text"
                return template_text, "LLM (guarded)", self.model
            self.used = True
            return candidate, f"OpenAI ({self.model})", self.model
        except Exception as exc:
            self.status = f"Fallback to rule-based (API error: {exc.__class__.__name__})"
            return template_text, "Fallback (rule-based)", ""

    def rewrite(self, role: str, template_text: str, facts: Dict[str, object]) -> str:
        """Backward-compatible wrapper returning rewritten prose only."""
        text, _, _ = self.rewrite_with_meta(role, template_text, facts)
        return text


def _pick_leader(evaluations: List[CandidateEvaluation]) -> Optional[CandidateEvaluation]:
    """Pick highest-scoring eligible candidate, or None if all are rejected."""
    eligible = [ev for ev in evaluations if ev.status == "eligible"]
    if not eligible:
        return None
    return max(eligible, key=lambda ev: ev.final_score)


def proposer_build_message(
    round_num: int,
    evaluations: List[CandidateEvaluation],
    leader: Optional[CandidateEvaluation],
    previous_mitigation: Optional[str],
    rewriter: ExplanationRewriter,
) -> ProposerMessage:
    """Proposer agent picks top candidates and states quantitative rationale."""
    eligible = [ev for ev in evaluations if ev.status == "eligible"]
    top_names = tuple(ev.material.name for ev in eligible[:3])

    if leader is None:
        text = (
            "No candidate satisfies both max mass and max cost constraints. "
            "Recommend relaxing mass or cost targets, or switching to a ribbed/multi-material geometry."
        )
        return ProposerMessage(
            round_num=round_num,
            leader_name="None",
            top_candidates=(),
            text=text,
        )

    alt_text = (
        f" Runners-up: {', '.join(top_names[1:])}." if len(top_names) > 1 else ""
    )
    mit_clause = f" After applying mitigation '{previous_mitigation}'," if previous_mitigation else ""
    beta_str = "inf" if leader.reliability.beta == float("inf") else f"{leader.reliability.beta:.2f}"
    draft = (
        f"Round {round_num}:{mit_clause} I propose {leader.material.name} "
        f"(join: {leader.join_method}) as the leading candidate. "
        f"Mass is {leader.physics.mass_kg:.2f} kg, total cost is INR {leader.cost.total_cost_inr:,.0f}, "
        f"Ashby index is {leader.physics.ashby_index:.1f}, reliability index beta={beta_str} "
        f"(Rel={leader.reliability.reliability:.4f}), Critic survival Surv={leader.critic.survival:.3f}, "
        f"and composite Score={leader.final_score:.4f}.{alt_text}"
    )
    facts = {
        "material": leader.material.name,
        "mass_kg": round(leader.physics.mass_kg, 2),
        "cost_inr": round(leader.cost.total_cost_inr, 0),
        "ashby_index": round(leader.physics.ashby_index, 1),
        "beta": beta_str,
        "rel": round(leader.reliability.reliability, 4),
        "surv": round(leader.critic.survival, 3),
        "score": round(leader.final_score, 4),
        "join_method": leader.join_method,
    }
    text, source_key, model_used = rewriter.rewrite_with_meta("Proposer", draft, facts)
    return ProposerMessage(
        round_num=round_num,
        leader_name=leader.material.name,
        top_candidates=top_names,
        text=text,
        mitigation_applied=previous_mitigation,
        mitigation_cost_inr=leader.cost.mitigation_cost_inr,
        join_method=leader.join_method,
        source_key=source_key,
        model_used=model_used,
    )


def critic_build_message(
    round_num: int,
    leader: Optional[CandidateEvaluation],
    rewriter: ExplanationRewriter,
) -> tuple[CriticMessage, Optional[TriggeredFlaw]]:
    """Critic agent evaluates all active flaws on the leader and challenges the worst one."""
    if leader is None:
        return (
            CriticMessage(
                round_num=round_num,
                target_name="None",
                challenged_rule_id=None,
                challenged_rule_name=None,
                flaw_probability=0.0,
                survival_before=0.0,
                text="All candidates violate hard mass/cost limits; no feasible leader to critique.",
            ),
            None,
        )

    worst = leader.critic.worst_flaw
    if worst is None:
        draft = (
            f"Round {round_num}: No unmitigated flaw rules remain active for {leader.material.name}. "
            f"Current survival factor is Surv={leader.critic.survival:.3f}. Challenge closed."
        )
        c_text, c_key, c_model = rewriter.rewrite_with_meta(
            "Critic",
            draft,
            {"material": leader.material.name, "surv": round(leader.critic.survival, 3)},
        )
        return (
            CriticMessage(
                round_num=round_num,
                target_name=leader.material.name,
                challenged_rule_id=None,
                challenged_rule_name=None,
                flaw_probability=0.0,
                survival_before=leader.critic.survival,
                text=c_text,
                source_key=c_key,
                model_used=c_model,
            ),
            None,
        )

    draft = (
        f"Round {round_num} challenge against {leader.material.name} "
        f"[rule_id={worst.rule_id}]: {worst.explanation} "
        f"This flaw carries p_k={worst.effective_p_k:.3f}, pulling survival down to "
        f"Surv={leader.critic.survival:.3f}. "
        f"Required action: {worst.mitigation} "
        f"(est. +INR {worst.mitigation_cost_inr:,.0f}, reduces p_k by {worst.mitigation_p_reduction * 100:.0f}%)."
    )
    evidence = {
        "rule_id": worst.rule_id,
        "rule_name": worst.name,
        "p_k": round(worst.effective_p_k, 3),
        "surv": round(leader.critic.survival, 3),
        "mitigation_cost_inr": worst.mitigation_cost_inr,
        "reduction_pct": round(worst.mitigation_p_reduction * 100, 0),
        "galvanic_diff_V": round(leader.critic.galvanic_diff_V, 2),
    }
    text, source_key, model_used = rewriter.rewrite_with_meta("Critic", draft, evidence)
    return (
        CriticMessage(
            round_num=round_num,
            target_name=leader.material.name,
            challenged_rule_id=worst.rule_id,
            challenged_rule_name=worst.name,
            flaw_probability=worst.effective_p_k,
            survival_before=leader.critic.survival,
            text=text,
            evidence=evidence,
            source_key=source_key,
            model_used=model_used,
        ),
        worst,
    )


def apply_mitigation(
    mitigations: Dict[str, MitigationState],
    material_name: str,
    flaw: TriggeredFlaw,
) -> Dict[str, MitigationState]:
    """Return updated mitigations dict with `flaw`'s mitigation applied to `material_name`."""
    updated = dict(mitigations)
    current = updated.get(material_name, MitigationState(applied_rule_ids=set()))
    if flaw.rule_id in current.applied_rule_ids:
        return updated

    new_ids = set(current.applied_rule_ids)
    new_ids.add(flaw.rule_id)
    new_notes = list(current.notes) if current.notes else []
    new_notes.append(f"{flaw.name}: {flaw.mitigation} (+INR {flaw.mitigation_cost_inr:,.0f})")
    updated[material_name] = MitigationState(
        applied_rule_ids=new_ids,
        extra_cost_inr=current.extra_cost_inr + flaw.mitigation_cost_inr,
        join_method=flaw.mitigation_join_method,
        notes=new_notes,
    )
    return updated


def run_battle(
    materials: List[Material],
    spec: PartSpec,
    rules: List[CriticRule],
    weights: Mapping[str, float],
    use_critic: bool = True,
    max_rounds: int = config.MAX_BATTLE_ROUNDS,
    survival_threshold: float = config.SURVIVAL_THRESHOLD,
    mc_runs: int = config.DEFAULT_MC_RUNS,
    seed: Optional[int] = config.DEFAULT_SEED,
    use_llm: bool = False,
    llm_model: str = config.DEFAULT_LLM_MODEL,
) -> BattleResult:
    """Deterministic Judge loop running Proposer vs Critic for up to `max_rounds`.

    Stops early when:
      - No eligible candidate exists (all rejected for mass/cost).
      - Critic loop is disabled (single-agent baseline mode).
      - The current leader achieves Surv >= survival_threshold.
      - No unmitigated flaw rules remain to address on the current leader.
    """
    rewriter = ExplanationRewriter(enabled=use_llm, model=llm_model)
    mitigations: Dict[str, MitigationState] = {}
    rounds: List[RoundRecord] = []
    last_mitigation_label: Optional[str] = None
    stopped_reason = f"Reached max rounds ({max_rounds})"

    effective_max_rounds = max(1, int(max_rounds)) if use_critic else 1
    evals: List[CandidateEvaluation] = []

    for round_num in range(1, effective_max_rounds + 1):
        evals = evaluate_all_candidates(
            materials=materials,
            spec=spec,
            rules=rules,
            weights=weights,
            mitigations=mitigations,
            use_critic=use_critic,
            mc_samples=mc_runs,
            seed=seed,
        )
        leader = _pick_leader(evals)
        prop_msg = proposer_build_message(
            round_num=round_num,
            evaluations=evals,
            leader=leader,
            previous_mitigation=last_mitigation_label,
            rewriter=rewriter,
        )

        if not use_critic:
            critic_msg = CriticMessage(
                round_num=round_num,
                target_name=leader.material.name if leader else "None",
                challenged_rule_id=None,
                challenged_rule_name=None,
                flaw_probability=0.0,
                survival_before=1.0,
                text="Single-agent baseline mode active: Critic loop skipped (Surv fixed at 1.000).",
            )
            stopped_reason = "Single-agent baseline (Critic disabled)"
            rounds.append(
                RoundRecord(
                    round_num=round_num,
                    evaluations=evals,
                    leader=leader,
                    proposer_message=prop_msg,
                    critic_message=critic_msg,
                    mitigation_action=None,
                    stopped_reason=stopped_reason,
                )
            )
            break

        critic_msg, worst_flaw = critic_build_message(round_num, leader, rewriter)

        if leader is None:
            stopped_reason = "All candidates rejected (exceeded mass or cost limits)"
            rounds.append(
                RoundRecord(
                    round_num=round_num,
                    evaluations=evals,
                    leader=None,
                    proposer_message=prop_msg,
                    critic_message=critic_msg,
                    mitigation_action=None,
                    stopped_reason=stopped_reason,
                )
            )
            break

        if leader.critic.survival >= survival_threshold:
            stopped_reason = (
                f"Leader {leader.material.name} survived "
                f"(Surv={leader.critic.survival:.3f} >= {survival_threshold:.2f})"
            )
            rounds.append(
                RoundRecord(
                    round_num=round_num,
                    evaluations=evals,
                    leader=leader,
                    proposer_message=prop_msg,
                    critic_message=critic_msg,
                    mitigation_action=None,
                    stopped_reason=stopped_reason,
                )
            )
            break

        if worst_flaw is None:
            stopped_reason = (
                f"No unmitigated flaws left for {leader.material.name} "
                f"(Surv={leader.critic.survival:.3f})"
            )
            rounds.append(
                RoundRecord(
                    round_num=round_num,
                    evaluations=evals,
                    leader=leader,
                    proposer_message=prop_msg,
                    critic_message=critic_msg,
                    mitigation_action=None,
                    stopped_reason=stopped_reason,
                )
            )
            break

        mit_action = (
            f"Applied to {leader.material.name}: {worst_flaw.mitigation} "
            f"(+INR {worst_flaw.mitigation_cost_inr:,.0f}, "
            f"p_{worst_flaw.rule_id} reduced {worst_flaw.mitigation_p_reduction * 100:.0f}%)"
        )
        rounds.append(
            RoundRecord(
                round_num=round_num,
                evaluations=evals,
                leader=leader,
                proposer_message=prop_msg,
                critic_message=critic_msg,
                mitigation_action=mit_action,
                stopped_reason=None,
            )
        )
        mitigations = apply_mitigation(mitigations, leader.material.name, worst_flaw)
        last_mitigation_label = worst_flaw.mitigation

        # If this was the last round, re-score once after final mitigation so
        # the final table reflects the Proposer's last response.
        if round_num == effective_max_rounds:
            evals = evaluate_all_candidates(
                materials=materials,
                spec=spec,
                rules=rules,
                weights=weights,
                mitigations=mitigations,
                use_critic=use_critic,
                mc_samples=mc_runs,
                seed=seed,
            )

    mc_result = run_ranking_monte_carlo(
        materials=materials,
        spec=spec,
        rules=rules,
        weights=weights,
        n_runs=mc_runs,
        seed=seed,
        mitigations=mitigations,
        use_critic=use_critic,
    )
    final_evals = attach_p_best(evals, mc_result)
    winner = _pick_leader(final_evals)

    return BattleResult(
        rounds=rounds,
        final_evaluations=final_evals,
        mc_result=mc_result,
        winner=winner,
        stopped_reason=stopped_reason,
        use_critic=use_critic,
        llm_used=rewriter.used,
        llm_status=rewriter.status,
        mitigations=mitigations,
    )
