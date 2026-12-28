"""Official Google Gemini SDK client wrapper with caching, deduplication, and retries.

Never falls back to hardcoded/mock AI responses when Gemini fails or quota is exhausted.
"""

from __future__ import annotations

import asyncio
import json
import random
from typing import Any

from backend.cache import build_cache_key, get_cached, set_cached
from backend.config import GeminiRole, load_settings, resolve_role_key
from backend.usage_manager import (
    check_budget,
    record_cache_hit,
    record_error,
    record_success,
)

_SEMAPHORE = asyncio.Semaphore(1)
_IN_FLIGHT: dict[str, asyncio.Future[dict[str, Any]]] = {}


def _sanitize_error(err: Exception) -> str:
    msg = str(err)
    for env_name in (
        "GEMINI_API_KEY",
        "GEMINI_API_KEY_1",
        "GEMINI_API_KEY_2",
        "GEMINI_API_KEY_3",
        "GEMINI_API_KEY_4",
    ):
        import os

        secret = os.getenv(env_name)
        if secret and secret in msg:
            msg = msg.replace(secret, "[REDACTED]")
    return msg[:350]


async def call_gemini_json(
    *,
    role: GeminiRole,
    system_instruction: str,
    prompt_text: str,
    schema: dict[str, Any],
    cache_payload: Any,
    image_mime_type: str | None = None,
    image_base64: str | None = None,
    bypass_cache: bool = False,
) -> dict[str, Any]:
    """Invoke Gemini Interactions API with structured JSON output and accounting."""
    settings = load_settings()
    api_key, key_source = resolve_role_key(role)
    if not api_key:
        err_msg = f"No Gemini API key configured for role '{role}'."
        record_error(role, err_msg)
        raise RuntimeError(err_msg)

    cache_key = build_cache_key(role, settings.model, cache_payload)
    if not bypass_cache:
        cached = get_cached(cache_key)
        if cached is not None:
            record_cache_hit(role)
            return {
                "data": cached,
                "cached": True,
                "model": settings.model,
                "keySource": key_source,
                "totalTokens": 0,
            }

    existing = _IN_FLIGHT.get(cache_key)
    if existing is not None:
        return await existing

    loop = asyncio.get_running_loop()
    fut: asyncio.Future[dict[str, Any]] = loop.create_future()
    _IN_FLIGHT[cache_key] = fut

    try:
        async with _SEMAPHORE:
            check_budget(role)
            result = await _execute_with_backoff(
                api_key=api_key,
                role=role,
                model=settings.model,
                max_output_tokens=settings.max_output_tokens,
                system_instruction=system_instruction,
                prompt_text=prompt_text,
                schema=schema,
                image_mime_type=image_mime_type,
                image_base64=image_base64,
            )
            set_cached(cache_key, role, result["data"])
            result["keySource"] = key_source
            fut.set_result(result)
            return result
    except Exception as exc:
        safe_msg = _sanitize_error(exc)
        record_error(role, safe_msg)
        fut.set_exception(RuntimeError(safe_msg))
        raise RuntimeError(safe_msg) from exc
    finally:
        _IN_FLIGHT.pop(cache_key, None)


async def _execute_with_backoff(
    *,
    api_key: str,
    role: GeminiRole,
    model: str,
    max_output_tokens: int,
    system_instruction: str,
    prompt_text: str,
    schema: dict[str, Any],
    image_mime_type: str | None,
    image_base64: str | None,
) -> dict[str, Any]:
    from google import genai  # Official google-genai SDK

    client = genai.Client(api_key=api_key)

    contents: list[dict[str, Any]] = [{"type": "text", "text": prompt_text}]
    if image_mime_type and image_base64:
        contents.append(
            {
                "type": "image",
                "mime_type": image_mime_type,
                "data": image_base64,
            }
        )

    last_err: Exception | None = None
    for attempt in range(3):
        try:
            response = await asyncio.to_thread(
                client.interactions.create,
                model=model,
                store=False,
                system_instruction=system_instruction,
                input=contents if len(contents) > 1 else prompt_text,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": schema,
                },
                generation_config={
                    "thinking_level": "low",
                    "max_output_tokens": max_output_tokens,
                },
            )
            raw_text = getattr(response, "output_text", "") or ""
            parsed = json.loads(raw_text)
            usage = getattr(response, "usage", None)
            in_tok = int(getattr(usage, "total_input_tokens", 0) or 0)
            out_tok = int(getattr(usage, "total_output_tokens", 0) or 0)
            thought_tok = int(getattr(usage, "total_thought_tokens", 0) or 0)
            tot_tok = int(getattr(usage, "total_tokens", in_tok + out_tok + thought_tok) or 0)

            record_success(role, in_tok, out_tok, thought_tok, tot_tok)
            return {
                "data": parsed,
                "cached": False,
                "model": model,
                "totalTokens": tot_tok,
            }
        except Exception as exc:
            last_err = exc
            msg = str(exc).lower()
            retryable = any(code in msg for code in ("429", "500", "502", "503", "504", "timeout"))
            if not retryable or attempt == 2:
                raise
            delay = (0.7 * (2**attempt)) + random.uniform(0, 0.35)
            await asyncio.sleep(delay)

    raise RuntimeError(f"Gemini call failed after retries: {last_err}")
