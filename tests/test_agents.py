"""Unit tests for core/agents.py."""

import config
from core.agents import ExplanationRewriter, run_battle
from core.critic_rules import load_critic_rules
from core.materials import PartSpec, load_materials


def test_battle_stops_within_max_rounds_and_mitigates():
    materials = load_materials()
    rules = load_critic_rules()
    spec = PartSpec("Battery Tray", 1.2, 1.6, 20_000.0, 2500.0, 55.0, 25_000.0, 100_000, "Mild Steel")
    weights = {"weight": 0.45, "cost": 0.35, "joining_repair": 0.20}

    res = run_battle(materials, spec, rules, weights, use_critic=True, mc_runs=500, seed=config.DEFAULT_SEED)
    assert 1 <= len(res.rounds) <= config.MAX_BATTLE_ROUNDS
    assert res.winner is not None
    assert res.winner.status == "eligible"
    # Verify mitigation added cost when applied
    if res.winner.applied_mitigations:
        assert res.winner.cost.mitigation_cost_inr > 0


def test_battle_all_rejected_stops_immediately():
    materials = load_materials()
    rules = load_critic_rules()
    impossible_spec = PartSpec("Impossible", 1.2, 1.6, 20_000.0, 2500.0, 1.0, 100.0, 100_000, "Mild Steel")
    res = run_battle(materials, impossible_spec, rules, config.DEFAULT_WEIGHTS, use_critic=True, mc_runs=300, seed=42)
    assert len(res.rounds) == 1
    assert res.winner is None
    assert "rejected" in res.stopped_reason.lower()


def test_single_agent_baseline_skips_critic():
    materials = load_materials()
    rules = load_critic_rules()
    spec = PartSpec("Battery Tray", 1.2, 1.6, 20_000.0, 2500.0, 55.0, 25_000.0, 100_000, "Mild Steel")
    res = run_battle(materials, spec, rules, config.DEFAULT_WEIGHTS, use_critic=False, mc_runs=500, seed=42)
    assert len(res.rounds) == 1
    assert all(ev.critic.survival == 1.0 for ev in res.final_evaluations)


def test_llm_rewriter_falls_back_cleanly_without_key(monkeypatch):
    from core.gemini_pool import GeminiKeyPool

    monkeypatch.delenv(config.DEFAULT_LLM_ENV_VAR, raising=False)
    empty_pool = GeminiKeyPool(keys=[])
    rewriter = ExplanationRewriter(enabled=True, gemini_pool=empty_pool)
    draft = "Mass is 32.10 kg and Surv=0.820."
    assert rewriter.rewrite("Proposer", draft, {"mass": 32.1}) == draft
    assert rewriter.used is False
    assert "fallback" in rewriter.status.lower()
