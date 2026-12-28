"""Thread-safe Gemini API round-robin key pool with automatic failover.

Uses Google's official OpenAI-compatible Gemini endpoint:
    https://generativelanguage.googleapis.com/v1beta/openai/

Keys are loaded from environment variables or a local git-ignored `.env` file:
    GEMINI_API_KEY_1, GEMINI_API_KEY_2, GEMINI_API_KEY_3, GEMINI_API_KEY_4
    (and/or comma-separated GEMINI_API_KEYS, or single GEMINI_API_KEY).

On every call the pool advances a round-robin pointer so requests rotate across
Key 1 -> Key 2 -> Key 3 -> Key 4 -> Key 1. When a key encounters a rate limit,
quota exhaustion, invalid key, or transient API error, it is placed on cooldown
or marked exhausted and the request immediately fails over to the next healthy
key in the ring.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional, Tuple

import config

ClientFactory = Callable[[str, str, float], Any]


def mask_key(api_key: str) -> str:
    """Mask an API key for safe UI/log display (never exposes full secret)."""
    cleaned = api_key.strip()
    if len(cleaned) <= 8:
        return "****"
    return f"{cleaned[:4]}...{cleaned[-4:]}"


def parse_env_file(env_path: Path) -> Dict[str, str]:
    """Minimal dependency-free `.env` parser supporting KEY=VALUE lines."""
    values: Dict[str, str] = {}
    if not env_path.exists():
        return values
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        key = k.strip()
        val = v.strip().strip('"').strip("'")
        if key:
            values[key] = val
    return values


def load_dotenv_into_environ(env_path: Optional[Path] = None, override: bool = False) -> None:
    """Load key/value pairs from `.env` into `os.environ`."""
    path = Path(env_path) if env_path is not None else config.ENV_FILE_PATH
    for k, v in parse_env_file(path).items():
        if override or k not in os.environ or not os.environ[k].strip():
            os.environ[k] = v


def save_gemini_keys_to_env(
    keys: List[str],
    model: Optional[str] = None,
    env_path: Optional[Path] = None,
) -> Path:
    """Persist up to 4 Gemini API keys and optional model into local git-ignored `.env`."""
    path = Path(env_path) if env_path is not None else config.ENV_FILE_PATH
    existing = parse_env_file(path)

    cleaned = [k.strip() for k in keys if k and k.strip()]
    # Clear old numbered/list vars before writing fresh slots
    for var in config.GEMINI_KEY_ENV_VARS:
        existing.pop(var, None)
        os.environ.pop(var, None)
    existing.pop(config.GEMINI_KEYS_LIST_ENV_VAR, None)

    for idx, key_val in enumerate(cleaned[:4]):
        var = config.GEMINI_KEY_ENV_VARS[idx]
        existing[var] = key_val
        os.environ[var] = key_val

    if model and model.strip():
        existing[config.GEMINI_MODEL_ENV_VAR] = model.strip()
        os.environ[config.GEMINI_MODEL_ENV_VAR] = model.strip()

    lines = [
        "# MatDuel local environment (auto-managed, git-ignored - DO NOT COMMIT)",
    ]
    for k, v in existing.items():
        lines.append(f"{k}={v}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def collect_gemini_keys(env_path: Optional[Path] = None) -> List[str]:
    """Collect deduplicated Gemini API keys from `.env` and `os.environ`."""
    load_dotenv_into_environ(env_path=env_path, override=False)

    found: List[str] = []
    seen: set[str] = set()

    def _add(raw: str) -> None:
        val = raw.strip()
        if val and val not in seen:
            seen.add(val)
            found.append(val)

    for var in config.GEMINI_KEY_ENV_VARS:
        _add(os.getenv(var, ""))

    csv_keys = os.getenv(config.GEMINI_KEYS_LIST_ENV_VAR, "")
    if csv_keys:
        for part in csv_keys.split(","):
            _add(part)

    _add(os.getenv(config.GEMINI_SINGLE_KEY_ENV_VAR, ""))
    return found


class _GeminiHttpError(RuntimeError):
    """Lightweight HTTP error carrying status_code for failover classification."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


class _StdlibChatClient:
    """Zero-dependency OpenAI-compatible REST client using Python's stdlib urllib.

    Avoids importing compiled extension DLLs (like `jiter`) that Windows
    Application Control policies may block.
    """

    def __init__(self, api_key: str, base_url: str, timeout_s: float) -> None:
        self._api_key = api_key
        self._endpoint = base_url.rstrip("/") + "/chat/completions"
        self._timeout_s = timeout_s
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.25,
        max_tokens: int = 240,
    ) -> Any:
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        req = urllib.request.Request(
            self._endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise _GeminiHttpError(exc.code, f"HTTP {exc.code}: {body[:320]}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Network error: {exc.reason}") from exc

        choices = data.get("choices") or []
        content = ""
        if choices:
            content = (choices[0].get("message") or {}).get("content") or ""
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )


def _default_client_factory(api_key: str, base_url: str, timeout_s: float) -> Any:
    """Create a stdlib HTTP client pointed at Google's Gemini OpenAI-compat endpoint."""
    return _StdlibChatClient(api_key=api_key, base_url=base_url, timeout_s=timeout_s)


def classify_api_error(exc: Exception) -> Tuple[str, float, str]:
    """Classify a Gemini API exception into (status, cooldown_seconds, short_reason).

    Returns status in {'exhausted', 'cooldown'}.
    """
    msg = str(exc).lower()
    exc_name = exc.__class__.__name__
    status_code = getattr(exc, "status_code", None)

    if (
        status_code in (401, 403)
        or "invalid api key" in msg
        or "invalid auth key" in msg
        or "api_key_invalid" in msg
        or "api key not valid" in msg
        or "unauthorized" in msg
        or "permission denied" in msg
    ):
        return "exhausted", 0.0, f"Invalid/unauthorized key ({exc_name})"

    if (
        "insufficient_quota" in msg
        or "quota exceeded" in msg
        or "perday" in msg
        or "per day" in msg
        or "billing" in msg
        or "exceeded your current quota" in msg
    ):
        return "exhausted", 0.0, f"Quota exhausted ({exc_name})"

    if status_code == 429 or "rate limit" in msg or "resource_exhausted" in msg or "too many requests" in msg:
        return "cooldown", config.GEMINI_RATE_LIMIT_COOLDOWN_S, f"Rate limited 429 ({exc_name})"

    return "cooldown", config.GEMINI_TRANSIENT_COOLDOWN_S, f"Transient error ({exc_name})"


@dataclass
class KeySlot:
    """Runtime health and usage telemetry for one Gemini API key."""

    slot_id: int
    api_key: str
    masked: str
    status: str = "active"  # "active", "cooldown", "exhausted"
    cooldown_until: float = 0.0
    requests_ok: int = 0
    requests_failed: int = 0
    last_role: str = ""
    last_used_ts: Optional[float] = None
    last_error: str = ""
    client: Any = field(default=None, repr=False)

    @property
    def label(self) -> str:
        return f"Key {self.slot_id} ({self.masked})"

    def refresh_status(self, now: float) -> str:
        """Promote cooled-down keys back to active once cooldown expires."""
        if self.status == "cooldown" and now >= self.cooldown_until:
            self.status = "active"
            self.cooldown_until = 0.0
        return self.status

    def is_available(self, now: float) -> bool:
        return self.refresh_status(now) == "active"

    def to_public_dict(self, now: float) -> Dict[str, Any]:
        self.refresh_status(now)
        remaining = max(0.0, self.cooldown_until - now) if self.status == "cooldown" else 0.0
        return {
            "slot_id": self.slot_id,
            "label": self.label,
            "masked": self.masked,
            "status": self.status,
            "cooldown_remaining_s": round(remaining, 1),
            "requests_ok": self.requests_ok,
            "requests_failed": self.requests_failed,
            "last_role": self.last_role,
            "last_used_ts": self.last_used_ts,
            "last_error": self.last_error,
        }


@dataclass(frozen=True)
class GeminiCallResult:
    """Outcome of a single round-robin Gemini chat completion call."""

    text: str
    key_label: str
    slot_id: int
    model: str
    failovers: int = 0


class GeminiKeyPool:
    """Thread-safe round-robin manager for multiple Gemini API keys."""

    def __init__(
        self,
        keys: Optional[List[str]] = None,
        model: Optional[str] = None,
        base_url: str = config.GEMINI_OPENAI_BASE_URL,
        timeout_s: float = config.DEFAULT_LLM_TIMEOUT_S,
        client_factory: Optional[ClientFactory] = None,
    ) -> None:
        self._lock = threading.Lock()
        self.base_url = base_url
        self.timeout_s = timeout_s
        self._client_factory = client_factory or _default_client_factory
        self._next_index = 0
        self.total_requests = 0
        self.total_failovers = 0
        self.last_used_label = ""
        self.model = (
            model
            or os.getenv(config.GEMINI_MODEL_ENV_VAR, "").strip()
            or config.DEFAULT_GEMINI_MODEL
        )
        raw_keys = keys if keys is not None else collect_gemini_keys()
        self._slots: List[KeySlot] = [
            KeySlot(slot_id=i + 1, api_key=k.strip(), masked=mask_key(k))
            for i, k in enumerate(raw_keys)
            if k and k.strip()
        ]

    @property
    def has_keys(self) -> bool:
        with self._lock:
            return len(self._slots) > 0

    def key_count(self) -> int:
        with self._lock:
            return len(self._slots)

    def reload(self, keys: Optional[List[str]] = None, model: Optional[str] = None) -> None:
        """Hot-reload API keys and model without restarting the server."""
        with self._lock:
            raw_keys = keys if keys is not None else collect_gemini_keys()
            self._slots = [
                KeySlot(slot_id=i + 1, api_key=k.strip(), masked=mask_key(k))
                for i, k in enumerate(raw_keys)
                if k and k.strip()
            ]
            self._next_index = 0
            if model and model.strip():
                self.model = model.strip()
            else:
                env_model = os.getenv(config.GEMINI_MODEL_ENV_VAR, "").strip()
                if env_model:
                    self.model = env_model

    def reset_health(self) -> None:
        """Clear exhausted and cooldown flags on all keys so they can be retried."""
        with self._lock:
            for slot in self._slots:
                slot.status = "active"
                slot.cooldown_until = 0.0
                slot.last_error = ""

    def _get_or_create_client(self, slot: KeySlot) -> Any:
        if slot.client is None:
            slot.client = self._client_factory(slot.api_key, self.base_url, self.timeout_s)
        return slot.client

    def _pick_next_order(self) -> List[KeySlot]:
        """Return currently available slots ordered starting at `_next_index`."""
        now = time.monotonic()
        n = len(self._slots)
        if n == 0:
            return []
        ordered: List[KeySlot] = []
        start = self._next_index % n
        for offset in range(n):
            slot = self._slots[(start + offset) % n]
            if slot.is_available(now):
                ordered.append(slot)
        # Advance pointer strictly by 1 slot for fair round-robin rotation
        self._next_index = (start + 1) % n
        return ordered

    def generate(
        self,
        prompt: str,
        role: str = "Agent",
        system_prompt: Optional[str] = None,
        temperature: float = 0.25,
        max_tokens: int = 240,
    ) -> GeminiCallResult:
        """Execute a chat completion using the next available Gemini key in round-robin.

        Automatically retries on subsequent healthy keys if a key hits 429,
        quota exhaustion, invalid credentials, or a transient failure.

        Raises:
            RuntimeError: If no keys are configured or every available key fails.
        """
        with self._lock:
            candidates = self._pick_next_order()
            model_name = self.model

        if not candidates:
            raise RuntimeError(
                "No active Gemini API keys available (all missing, exhausted, or on cooldown)."
            )

        messages: List[Dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        failovers = 0
        last_exc: Optional[Exception] = None

        for slot in candidates:
            try:
                with self._lock:
                    client = self._get_or_create_client(slot)
                response = client.chat.completions.create(
                    model=model_name,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                text = (response.choices[0].message.content or "").strip()
                if not text:
                    raise RuntimeError("Empty response from Gemini model.")

                now_wall = time.time()
                with self._lock:
                    slot.requests_ok += 1
                    slot.last_role = role
                    slot.last_used_ts = now_wall
                    slot.last_error = ""
                    slot.status = "active"
                    # Point next call right after the key that just succeeded
                    self._next_index = slot.slot_id % len(self._slots)
                    self.total_requests += 1
                    self.total_failovers += failovers
                    self.last_used_label = slot.label

                return GeminiCallResult(
                    text=text,
                    key_label=slot.label,
                    slot_id=slot.slot_id,
                    model=model_name,
                    failovers=failovers,
                )
            except Exception as exc:
                last_exc = exc
                failovers += 1
                new_status, cooldown_s, reason = classify_api_error(exc)
                now_mono = time.monotonic()
                with self._lock:
                    slot.requests_failed += 1
                    slot.last_role = role
                    slot.last_error = reason
                    slot.status = new_status
                    slot.cooldown_until = now_mono + cooldown_s if cooldown_s > 0 else 0.0

        with self._lock:
            self.total_failovers += max(0, failovers - 1)
        raise RuntimeError(
            f"All {len(candidates)} available Gemini API key(s) failed. Last error: {last_exc}"
        )

    def test_all_keys(self) -> List[Dict[str, Any]]:
        """Send a tiny ping prompt to every configured key to validate credentials & quota."""
        with self._lock:
            slots = list(self._slots)
            model_name = self.model

        results: List[Dict[str, Any]] = []
        for slot in slots:
            t0 = time.monotonic()
            try:
                with self._lock:
                    client = self._get_or_create_client(slot)
                resp = client.chat.completions.create(
                    model=model_name,
                    messages=[{"role": "user", "content": "Reply with OK"}],
                    temperature=0.0,
                    max_tokens=8,
                )
                reply = (resp.choices[0].message.content or "").strip()
                latency_ms = round((time.monotonic() - t0) * 1000.0, 0)
                with self._lock:
                    slot.status = "active"
                    slot.cooldown_until = 0.0
                    slot.last_error = ""
                    slot.requests_ok += 1
                    slot.last_used_ts = time.time()
                    slot.last_role = "Healthcheck"
                results.append(
                    {
                        "slot_id": slot.slot_id,
                        "label": slot.label,
                        "ok": True,
                        "status": "active",
                        "latency_ms": latency_ms,
                        "reply": reply[:24],
                    }
                )
            except Exception as exc:
                new_status, cooldown_s, reason = classify_api_error(exc)
                with self._lock:
                    slot.status = new_status
                    slot.cooldown_until = time.monotonic() + cooldown_s if cooldown_s > 0 else 0.0
                    slot.last_error = reason
                    slot.requests_failed += 1
                results.append(
                    {
                        "slot_id": slot.slot_id,
                        "label": slot.label,
                        "ok": False,
                        "status": new_status,
                        "latency_ms": round((time.monotonic() - t0) * 1000.0, 0),
                        "error": reason,
                    }
                )
        return results

    def status_snapshot(self) -> Dict[str, Any]:
        """Return JSON-safe telemetry snapshot with masked keys only."""
        now = time.monotonic()
        with self._lock:
            slots_pub = [s.to_public_dict(now) for s in self._slots]
            active_count = sum(1 for s in slots_pub if s["status"] == "active")
            next_idx = (self._next_index % len(self._slots) + 1) if self._slots else None
            return {
                "configured": len(slots_pub) > 0,
                "total_keys": len(slots_pub),
                "active_keys": active_count,
                "model": self.model,
                "available_models": list(config.AVAILABLE_GEMINI_MODELS),
                "endpoint": self.base_url,
                "next_slot_id": next_idx,
                "last_used_label": self.last_used_label,
                "total_requests": self.total_requests,
                "total_failovers": self.total_failovers,
                "env_file_exists": config.ENV_FILE_PATH.exists(),
                "keys": slots_pub,
            }


# Process-wide shared pool used by Proposer and Critic agents
_GLOBAL_POOL_LOCK = threading.Lock()
_GLOBAL_POOL: Optional[GeminiKeyPool] = None


def get_gemini_pool() -> GeminiKeyPool:
    """Return the singleton process-wide GeminiKeyPool."""
    global _GLOBAL_POOL
    with _GLOBAL_POOL_LOCK:
        if _GLOBAL_POOL is None:
            _GLOBAL_POOL = GeminiKeyPool()
        return _GLOBAL_POOL
