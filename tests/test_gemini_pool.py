"""Unit tests for core/gemini_pool.py and Proposer/Critic round-robin integration."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from core.agents import ExplanationRewriter, critic_build_message, proposer_build_message
from core.critic_rules import load_critic_rules
from core.gemini_pool import (
    GeminiKeyPool,
    collect_gemini_keys,
    mask_key,
    save_gemini_keys_to_env,
)
from core.materials import PartSpec, load_materials
from core.scoring import evaluate_all_candidates
from server import app


class _FakeRateLimitError(Exception):
    def __init__(self, msg: str = "Rate limit exceeded", status_code: int = 429):
        super().__init__(msg)
        self.status_code = status_code


class _FakeQuotaError(Exception):
    def __init__(self, msg: str = "Quota exceeded for quota metric per day", status_code: int = 429):
        super().__init__(msg)
        self.status_code = status_code


def _make_fake_factory(behaviors: dict[str, list[object]], call_log: list[str]):
    """Build a client_factory returning deterministic responses/errors per API key."""

    def factory(api_key: str, _base_url: str, _timeout_s: float):
        def create(**kwargs):
            call_log.append(api_key)
            queue = behaviors.get(api_key)
            action = queue.pop(0) if queue else f"ok-from-{api_key}"
            if isinstance(action, Exception):
                raise action
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=str(action)))]
            )

        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    return factory


def test_mask_key_never_exposes_secret():
    masked = mask_key("AIzaSyABC123456789xyz")
    assert masked == "AIza...9xyz"
    assert "ABC123456789" not in masked


def test_strict_round_robin_across_four_keys():
    keys = ["KEY_ONE_0001", "KEY_TWO_0002", "KEY_THR_0003", "KEY_FOU_0004"]
    log: list[str] = []
    pool = GeminiKeyPool(keys=keys, client_factory=_make_fake_factory({}, log))

    slots = [pool.generate(f"msg {i}", role="Proposer" if i % 2 == 0 else "Critic").slot_id for i in range(6)]
    assert slots == [1, 2, 3, 4, 1, 2]
    assert log == keys + keys[:2]

    snap = pool.status_snapshot()
    assert snap["total_keys"] == 4
    assert snap["active_keys"] == 4
    assert snap["total_requests"] == 6
    # Verify raw keys are never leaked in status_snapshot
    for k in keys:
        assert k not in str(snap)


def test_failover_on_exhausted_and_rate_limited_keys():
    keys = ["KEY_ONE_0001", "KEY_TWO_0002", "KEY_THR_0003", "KEY_FOU_0004"]
    log: list[str] = []
    behaviors = {
        "KEY_ONE_0001": [_FakeQuotaError()],
        "KEY_TWO_0002": [_FakeRateLimitError()],
        "KEY_THR_0003": ["Response from key 3"],
        "KEY_FOU_0004": ["Response from key 4"],
    }
    pool = GeminiKeyPool(keys=keys, client_factory=_make_fake_factory(behaviors, log))

    r1 = pool.generate("hello", role="Proposer")
    assert r1.slot_id == 3
    assert r1.failovers == 2
    assert r1.text == "Response from key 3"

    snap = pool.status_snapshot()
    by_slot = {k["slot_id"]: k for k in snap["keys"]}
    assert by_slot[1]["status"] == "exhausted"
    assert by_slot[2]["status"] == "cooldown"
    assert by_slot[3]["status"] == "active"

    # Next request skips exhausted/cooldown keys and goes straight to Key 4
    r2 = pool.generate("world", role="Critic")
    assert r2.slot_id == 4
    assert r2.failovers == 0

    # Reset restores all keys back to active
    pool.reset_health()
    assert pool.status_snapshot()["active_keys"] == 4


def test_all_keys_exhausted_raises_cleanly_and_rewriter_falls_back():
    keys = ["KEY_ONE_0001", "KEY_TWO_0002"]
    log: list[str] = []
    behaviors = {
        "KEY_ONE_0001": [_FakeQuotaError()],
        "KEY_TWO_0002": [_FakeQuotaError()],
    }
    pool = GeminiKeyPool(keys=keys, client_factory=_make_fake_factory(behaviors, log))
    rewriter = ExplanationRewriter(enabled=True, gemini_pool=pool)

    draft = "Mass is 32.54 kg and Surv=0.865."
    text, src, _ = rewriter.rewrite_with_meta("Proposer", draft, {"mass": 32.54})
    assert text == draft
    assert "Fallback" in src
    assert rewriter.used is False


def test_proposer_and_critic_rotate_keys_and_guard_numbers():
    keys = ["KEY_ONE_0001", "KEY_TWO_0002", "KEY_THR_0003", "KEY_FOU_0004"]
    log: list[str] = []
    mats = load_materials()
    rules = load_critic_rules()
    spec = PartSpec("Battery Tray", 1.2, 1.6, 20_000.0, 2500.0, 55.0, 25_000.0, 100_000, "Mild Steel")
    evals = evaluate_all_candidates(mats, spec, rules, {"weight": 0.45, "cost": 0.35, "joining_repair": 0.20}, mc_samples=200, seed=42)
    leader = next(e for e in evals if e.status == "eligible")

    # Key 1 returns a valid rewrite preserving all numbers; Key 2 drops numbers -> guarded!
    def factory(api_key: str, _base_url: str, _timeout_s: float):
        def create(**kwargs):
            log.append(api_key)
            prompt_text = kwargs["messages"][-1]["content"]
            draft = prompt_text.split("Draft:\n", 1)[1]
            if api_key == "KEY_ONE_0001":
                content = draft
            else:
                content = "This option looks risky and needs review."
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
            )

        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    pool = GeminiKeyPool(keys=keys, client_factory=factory)
    rewriter = ExplanationRewriter(enabled=True, gemini_pool=pool)

    p_msg = proposer_build_message(1, evals, leader, None, rewriter)
    c_msg, _ = critic_build_message(1, leader, rewriter)

    assert p_msg.source_key.startswith("Key 1")
    assert c_msg.source_key.startswith("Key 2")
    assert "guarded" in c_msg.source_key
    assert log == ["KEY_ONE_0001", "KEY_TWO_0002"]


def test_save_and_collect_keys_from_dotenv(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    keys = ["TEST_A_1111", "TEST_B_2222", "TEST_C_3333", "TEST_D_4444"]
    save_gemini_keys_to_env(keys, model="gemini-2.5-flash", env_path=env_file)
    assert env_file.exists()

    # Clear env vars and confirm collect reads directly from .env
    for var in ("GEMINI_API_KEY_1", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3", "GEMINI_API_KEY_4", "GEMINI_API_KEYS", "GEMINI_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    loaded = collect_gemini_keys(env_path=env_file)
    assert loaded == keys


def test_server_gemini_status_and_reset_endpoints():
    client = TestClient(app)
    r = client.get("/api/gemini/status")
    assert r.status_code == 200
    data = r.json()
    assert "active_keys" in data and "available_models" in data

    r2 = client.post("/api/gemini/reset")
    assert r2.status_code == 200
