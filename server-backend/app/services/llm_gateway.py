"""
Multi-Provider LLM Failover & Circuit-Breaker Gateway (`llm_providers` table).
Routes requests strictly by `priority ASC`, enforces per-provider daily token quotas,
and automatically trips circuit-breaker cooldowns on 402 (balance exhausted), 429 (rate limit),
5xx or timeout — failing over seamlessly to the next configured provider!
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import decrypt_secret, mask_api_key
from app.models.entities import LlmProvider
from app.services.policy_store import get_policy


def _extract_json_block(text: str) -> dict[str, Any] | None:
    text = (text or "").strip()
    # Strip reasoning-model <think>...</think> tags if present
    text = re.sub(r"<think>[\s\S]*?</think>", "", text, flags=re.IGNORECASE).strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        pass
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None
    return None


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def serialize_llm_provider(p: LlmProvider) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    cd = _ensure_utc(p.cooldown_until)
    in_cooldown = bool(cd and cd > now)
    raw_key = decrypt_secret(p.api_key_encrypted)
    return {
        "id": p.id,
        "name": p.name,
        "provider_type": p.provider_type,
        "base_url": p.base_url,
        "model_name": p.model_name,
        "api_key_masked": mask_api_key(raw_key),
        "has_api_key": bool(raw_key),
        "priority": int(p.priority),
        "timeout_seconds": int(p.timeout_seconds),
        "daily_token_limit": p.daily_token_limit,
        "daily_tokens_used": int(p.daily_tokens_used),
        "daily_calls_count": int(p.daily_calls_count),
        "quota_date": p.quota_date.isoformat() if p.quota_date else None,
        "total_failures": int(p.total_failures),
        "in_cooldown": in_cooldown,
        "cooldown_until": cd.isoformat() if cd else None,
        "last_error": p.last_error,
        "is_enabled": bool(p.is_enabled),
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


async def _post_chat_completion(
    base_url: str,
    api_key: str,
    model_name: str,
    timeout_seconds: int,
    system_prompt: str,
    user_prompt: str,
) -> tuple[int, dict[str, Any] | str]:
    """Low-level HTTP call (easily mockable in pytest for deterministic failover verification)."""
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    policy = get_policy()
    temperature = float(policy.get("llm_temperature", 0.2))
    payload: dict[str, Any] = {
        "model": model_name,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if bool(policy.get("llm_force_json_object", False)):
        payload["response_format"] = {"type": "json_object"}
    async with httpx.AsyncClient(timeout=float(timeout_seconds)) as client:
        resp = await client.post(url, headers=headers, json=payload)
        try:
            body: dict[str, Any] | str = resp.json()
        except Exception:
            body = resp.text[:300]
        return resp.status_code, body


async def call_llm_with_failover(
    db: AsyncSession,
    system_prompt: str,
    user_prompt: str,
) -> tuple[dict[str, Any], str, str] | None:
    """
    Iterates enabled `llm_providers` by priority ASC.
    Returns (parsed_json, engine_tag, provider_name) on first success, or None if all failed/exhausted.
    """
    policy = get_policy()
    if not policy.get("llm_enable_stage2", True):
        return None

    rows = list(
        (
            await db.execute(
                select(LlmProvider)
                .where(LlmProvider.is_enabled.is_(True))
                .order_by(LlmProvider.priority.asc(), LlmProvider.id.asc())
            )
        ).scalars().all()
    )
    if not rows:
        return None

    now = datetime.now(timezone.utc)
    today = now.date()

    for provider in rows:
        # Reset daily counters if calendar date rolled over
        if provider.quota_date != today:
            provider.quota_date = today
            provider.daily_tokens_used = 0
            provider.daily_calls_count = 0

        # Skip if circuit breaker cooldown is active
        cd = _ensure_utc(provider.cooldown_until)
        if cd and cd > now:
            continue

        # Skip if daily token quota exceeded
        if provider.daily_token_limit is not None and provider.daily_tokens_used >= provider.daily_token_limit:
            provider.last_error = f"已达每日 Token 限额 ({provider.daily_tokens_used}/{provider.daily_token_limit})"
            continue

        api_key = decrypt_secret(provider.api_key_encrypted)
        if provider.provider_type == "openai_compatible" and not api_key:
            provider.last_error = "未配置有效 API Key"
            continue

        try:
            status_code, body = await _post_chat_completion(
                base_url=provider.base_url,
                api_key=api_key,
                model_name=provider.model_name,
                timeout_seconds=provider.timeout_seconds,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
            )

            if status_code == 200 and isinstance(body, dict):
                content = body["choices"][0]["message"]["content"]
                parsed = _extract_json_block(content)
                if parsed is not None:
                    tokens = int((body.get("usage") or {}).get("total_tokens", 0))
                    provider.daily_calls_count += 1
                    provider.daily_tokens_used += max(0, tokens)
                    provider.last_error = ""
                    provider.cooldown_until = None
                    await db.flush()
                    return parsed, f"llm:{provider.model_name}", provider.name
                # Invalid JSON from model -> short cooldown & fail over
                provider.total_failures += 1
                provider.cooldown_until = now + timedelta(minutes=5)
                provider.last_error = "模型返回内容无法解析为合法 JSON"
            elif status_code == 402:
                provider.total_failures += 1
                provider.cooldown_until = now + timedelta(minutes=60)
                provider.last_error = f"HTTP 402 余额不足/额度耗尽（已自动熔断 60 分钟并转移至备用平台）"
            elif status_code == 429:
                provider.total_failures += 1
                provider.cooldown_until = now + timedelta(minutes=10)
                provider.last_error = f"HTTP 429 触发平台限流（已自动熔断 10 分钟并转移至备用平台）"
            else:
                provider.total_failures += 1
                provider.cooldown_until = now + timedelta(minutes=5)
                provider.last_error = f"HTTP {status_code}: {str(body)[:180]}"
        except Exception as exc:
            provider.total_failures += 1
            provider.cooldown_until = now + timedelta(minutes=5)
            provider.last_error = f"请求异常: {str(exc)[:180]}"

        await db.flush()

    return None


async def _get_models_json(
    url: str,
    api_key: str,
    timeout_seconds: int,
) -> tuple[int, dict[str, Any] | list[Any] | str]:
    """Low-level GET call to list available models (mockable in pytest)."""
    headers = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    async with httpx.AsyncClient(timeout=float(timeout_seconds)) as client:
        resp = await client.get(url, headers=headers)
        try:
            body: dict[str, Any] | list[Any] | str = resp.json()
        except Exception:
            body = resp.text[:300]
        return resp.status_code, body


def _parse_model_ids(body: dict[str, Any] | list[Any] | str) -> list[str]:
    """Extract sorted unique model IDs from OpenAI `/models`, Ollama `/api/tags`, or plain list responses."""
    raw_items: list[Any] = []
    if isinstance(body, dict):
        if isinstance(body.get("data"), list):
            raw_items = body["data"]
        elif isinstance(body.get("models"), list):
            raw_items = body["models"]
    elif isinstance(body, list):
        raw_items = body

    seen: set[str] = set()
    models: list[str] = []
    for item in raw_items:
        mid = ""
        if isinstance(item, str):
            mid = item.strip()
        elif isinstance(item, dict):
            mid = str(item.get("id") or item.get("name") or item.get("model") or "").strip()
        if mid and mid not in seen:
            seen.add(mid)
            models.append(mid)
    models.sort(key=lambda s: s.lower())
    return models


async def fetch_provider_models(
    base_url: str,
    api_key: str = "",
    provider_type: str = "openai_compatible",
    timeout_seconds: int = 15,
) -> dict[str, Any]:
    """Fetches available model IDs from an OpenAI-compatible `/models` or Ollama `/api/tags` endpoint."""
    clean_base = base_url.strip().rstrip("/")
    if clean_base.endswith("/chat/completions"):
        clean_base = clean_base[: -len("/chat/completions")].rstrip("/")

    candidate_urls: list[str] = [f"{clean_base}/models"]
    if provider_type == "ollama":
        ollama_root = clean_base[:-3].rstrip("/") if clean_base.endswith("/v1") else clean_base
        candidate_urls.append(f"{ollama_root}/api/tags")

    start = time.perf_counter()
    last_error = "未能拉取到模型列表"
    last_url = candidate_urls[0]

    for url in candidate_urls:
        last_url = url
        try:
            status_code, body = await _get_models_json(url, api_key.strip(), timeout_seconds)
            latency_ms = round((time.perf_counter() - start) * 1000, 1)
            if status_code == 200:
                models = _parse_model_ids(body)
                if models:
                    return {
                        "reachable": True,
                        "models": models,
                        "count": len(models),
                        "latency_ms": latency_ms,
                        "endpoint": url,
                        "error": None,
                    }
                last_error = "接口连通成功，但未返回可用模型列表"
            elif status_code in (401, 403):
                last_error = f"鉴权失败 (HTTP {status_code})，请检查 API Key 是否正确"
                break
            else:
                detail = str(body)[:180]
                last_error = f"HTTP {status_code}: {detail}"
        except Exception as exc:
            last_error = f"请求失败: {str(exc)[:180]}"

    latency_ms = round((time.perf_counter() - start) * 1000, 1)
    return {
        "reachable": False,
        "models": [],
        "count": 0,
        "latency_ms": latency_ms,
        "endpoint": last_url,
        "error": last_error,
    }


async def test_provider_connectivity(provider: LlmProvider) -> dict[str, Any]:
    api_key = decrypt_secret(provider.api_key_encrypted)
    start = time.perf_counter()
    try:
        status_code, body = await _post_chat_completion(
            base_url=provider.base_url,
            api_key=api_key,
            model_name=provider.model_name,
            timeout_seconds=min(provider.timeout_seconds, 12),
            system_prompt="Return JSON {\"ok\": true}",
            user_prompt="ping",
        )
        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        if status_code == 200:
            return {"reachable": True, "latency_ms": latency_ms, "status_code": status_code, "error": None}
        return {"reachable": False, "latency_ms": latency_ms, "status_code": status_code, "error": str(body)[:200]}
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        return {"reachable": False, "latency_ms": latency_ms, "status_code": 0, "error": str(exc)[:200]}


async def test_prompt_against_pool(
    db: AsyncSession,
    scene: str,
    system_prompt: str,
    sample_input: dict[str, Any],
    provider_id: int | None = None,
    temperature: float | None = None,
    force_json_object: bool | None = None,
) -> dict[str, Any]:
    """Dry-run an admin-edited System Prompt + sample JSON input against a live provider without mutating audits."""
    provider: LlmProvider | None = None
    if provider_id is not None:
        provider = await db.get(LlmProvider, provider_id)
    else:
        provider = (
            await db.execute(
                select(LlmProvider)
                .where(LlmProvider.is_enabled.is_(True))
                .order_by(LlmProvider.priority.asc(), LlmProvider.id.asc())
                .limit(1)
            )
        ).scalar_one_or_none()

    if not provider:
        return {
            "ok": False,
            "provider_name": "",
            "model_name": "",
            "latency_ms": 0.0,
            "tokens_used": 0,
            "status_code": 0,
            "raw_content": "",
            "parsed_json": None,
            "json_valid": False,
            "missing_fields": [],
            "error": "当前未找到可用或已启用的 LLM 供应商通道，请先添加一个通道",
        }

    api_key = decrypt_secret(provider.api_key_encrypted)
    if provider.provider_type == "openai_compatible" and not api_key:
        return {
            "ok": False,
            "provider_name": provider.name,
            "model_name": provider.model_name,
            "latency_ms": 0.0,
            "tokens_used": 0,
            "status_code": 0,
            "raw_content": "",
            "parsed_json": None,
            "json_valid": False,
            "missing_fields": [],
            "error": f"通道「{provider.name}」尚未配置有效 API Key",
        }

    required_fields = (
        ["risk_score", "risk_level", "summary", "mismatch_reason", "elder_speech", "child_advice"]
        if scene == "static"
        else ["risk_level", "title", "ai_analysis", "elder_speech"]
    )
    user_prompt = json.dumps(sample_input, ensure_ascii=False)
    policy = get_policy()
    prev_temp = policy.get("llm_temperature", 0.2)
    prev_force = policy.get("llm_force_json_object", False)
    if temperature is not None:
        policy["llm_temperature"] = float(temperature)
    if force_json_object is not None:
        policy["llm_force_json_object"] = bool(force_json_object)

    start = time.perf_counter()
    try:
        status_code, body = await _post_chat_completion(
            base_url=provider.base_url,
            api_key=api_key,
            model_name=provider.model_name,
            timeout_seconds=min(int(provider.timeout_seconds), 30),
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        if status_code == 200 and isinstance(body, dict):
            raw_content = str(((body.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
            tokens_used = int((body.get("usage") or {}).get("total_tokens", 0))
            parsed = _extract_json_block(raw_content)
            missing = [f for f in required_fields if f not in (parsed or {})]
            return {
                "ok": True,
                "provider_name": provider.name,
                "model_name": provider.model_name,
                "latency_ms": latency_ms,
                "tokens_used": tokens_used,
                "status_code": status_code,
                "raw_content": raw_content,
                "parsed_json": parsed,
                "json_valid": parsed is not None,
                "missing_fields": missing,
                "error": None if parsed is not None else "模型返回内容未能解析为合法 JSON 对象",
            }
        return {
            "ok": False,
            "provider_name": provider.name,
            "model_name": provider.model_name,
            "latency_ms": latency_ms,
            "tokens_used": 0,
            "status_code": status_code,
            "raw_content": str(body)[:600],
            "parsed_json": None,
            "json_valid": False,
            "missing_fields": required_fields,
            "error": f"HTTP {status_code}: {str(body)[:220]}",
        }
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        return {
            "ok": False,
            "provider_name": provider.name,
            "model_name": provider.model_name,
            "latency_ms": latency_ms,
            "tokens_used": 0,
            "status_code": 0,
            "raw_content": "",
            "parsed_json": None,
            "json_valid": False,
            "missing_fields": required_fields,
            "error": f"请求异常: {str(exc)[:220]}",
        }
    finally:
        policy["llm_temperature"] = prev_temp
        policy["llm_force_json_object"] = prev_force


async def count_active_llm_providers(db: AsyncSession) -> int:
    now = datetime.now(timezone.utc)
    rows = list((await db.execute(select(LlmProvider).where(LlmProvider.is_enabled.is_(True)))).scalars().all())
    count = 0
    for p in rows:
        cd = _ensure_utc(p.cooldown_until)
        if cd and cd > now:
            continue
        if p.daily_token_limit is not None and p.daily_tokens_used >= p.daily_token_limit:
            continue
        count += 1
    return count
