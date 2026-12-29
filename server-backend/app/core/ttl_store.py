"""
Pluggable TTL Cache & Ephemeral State Store.
Supports:
  - RedisTTLStore  (Production Redis 7 via redis.asyncio)
  - MemoryTTLStore (Zero-dependency Windows local development with strict TTL & atomic NX semantics)

Managed Keyspaces:
  1. sg:bind_code:{6_digits}              (TTL = 600s, one-time consumption)
  2. sg:device_bind_code:{device_id}      (TTL = 600s, reverse lookup)
  3. sg:online:device:{device_id}         (TTL = 45s, heartbeat presence)
  4. sg:llm_cache:{sha256}                (TTL = 86400s, L1 LLM hot cache)
  5. sg:rate:event:{device}:{pkg}:{type}  (TTL = 6s, dynamic event debounce)
"""
from __future__ import annotations

import asyncio
import json
import random
import time
from abc import ABC, abstractmethod
from typing import Any

import redis.asyncio as aioredis

from app.core.config import get_settings


class BaseTTLStore(ABC):
    backend_name: str = "abstract"

    @abstractmethod
    async def get_str(self, key: str) -> str | None:
        ...

    @abstractmethod
    async def set_str(self, key: str, value: str, ttl: int) -> None:
        ...

    @abstractmethod
    async def set_nx(self, key: str, value: str, ttl: int) -> bool:
        ...

    @abstractmethod
    async def delete(self, *keys: str) -> int:
        ...

    @abstractmethod
    async def ttl_remaining(self, key: str) -> int:
        ...

    @abstractmethod
    async def ping(self) -> bool:
        ...

    @abstractmethod
    async def close(self) -> None:
        ...

    # ---------- Domain Helper Methods ----------
    async def issue_bind_code(
        self,
        device_id: str,
        elder_name: str,
        ttl_seconds: int,
        force_refresh: bool = False,
    ) -> tuple[str, int]:
        rev_key = f"sg:device_bind_code:{device_id}"
        existing_code = await self.get_str(rev_key)
        if existing_code and not force_refresh:
            rem = await self.ttl_remaining(f"sg:bind_code:{existing_code}")
            if rem > 15:
                return existing_code, rem

        # Invalidate old code if refreshing
        if existing_code:
            await self.delete(f"sg:bind_code:{existing_code}", rev_key)

        payload = json.dumps(
            {"device_id": device_id, "elder_name": elder_name, "created_at": int(time.time())},
            ensure_ascii=False,
        )
        for _ in range(40):
            code = f"{random.randint(100000, 999999)}"
            code_key = f"sg:bind_code:{code}"
            acquired = await self.set_nx(code_key, payload, ttl_seconds)
            if acquired:
                await self.set_str(rev_key, code, ttl_seconds)
                return code, ttl_seconds

        raise RuntimeError("Failed to allocate unique 6-digit bind code")

    async def consume_bind_code(self, code: str) -> dict[str, Any] | None:
        code_clean = code.strip()
        code_key = f"sg:bind_code:{code_clean}"
        raw = await self.get_str(code_key)
        if not raw:
            return None
        data = json.loads(raw)
        device_id = data.get("device_id", "")
        # One-time atomic consumption: delete forward & reverse keys immediately
        keys_to_del = [code_key]
        if device_id:
            keys_to_del.append(f"sg:device_bind_code:{device_id}")
        await self.delete(*keys_to_del)
        return data

    async def set_device_online(self, device_id: str, guard_enabled: bool, ttl_seconds: int) -> None:
        payload = json.dumps({"guard_enabled": guard_enabled, "ts": time.time()})
        await self.set_str(f"sg:online:device:{device_id}", payload, ttl_seconds)

    async def get_device_online(self, device_id: str) -> dict[str, Any] | None:
        raw = await self.get_str(f"sg:online:device:{device_id}")
        return json.loads(raw) if raw else None

    async def get_llm_cache(self, cache_key: str) -> dict[str, Any] | None:
        raw = await self.get_str(f"sg:llm_cache:{cache_key}")
        return json.loads(raw) if raw else None

    async def set_llm_cache(self, cache_key: str, data: dict[str, Any], ttl_seconds: int) -> None:
        await self.set_str(f"sg:llm_cache:{cache_key}", json.dumps(data, ensure_ascii=False), ttl_seconds)

    async def acquire_event_throttle(
        self, device_id: str, package_name: str, event_type: str, ttl_seconds: int
    ) -> bool:
        """Returns True if allowed (not throttled), False if duplicate within cooldown."""
        key = f"sg:rate:event:{device_id}:{package_name}:{event_type}"
        return await self.set_nx(key, "1", ttl_seconds)


class MemoryTTLStore(BaseTTLStore):
    """Coroutine-safe in-memory TTL store for pure Windows dev without Redis server."""

    backend_name = "memory"

    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float]] = {}
        self._lock = asyncio.Lock()

    def _purge_if_expired(self, key: str) -> None:
        item = self._data.get(key)
        if item is not None and item[1] <= time.monotonic():
            self._data.pop(key, None)

    async def get_str(self, key: str) -> str | None:
        async with self._lock:
            self._purge_if_expired(key)
            item = self._data.get(key)
            return item[0] if item else None

    async def set_str(self, key: str, value: str, ttl: int) -> None:
        async with self._lock:
            self._data[key] = (value, time.monotonic() + max(1, ttl))

    async def set_nx(self, key: str, value: str, ttl: int) -> bool:
        async with self._lock:
            self._purge_if_expired(key)
            if key in self._data:
                return False
            self._data[key] = (value, time.monotonic() + max(1, ttl))
            return True

    async def delete(self, *keys: str) -> int:
        async with self._lock:
            removed = 0
            for k in keys:
                if self._data.pop(k, None) is not None:
                    removed += 1
            return removed

    async def ttl_remaining(self, key: str) -> int:
        async with self._lock:
            self._purge_if_expired(key)
            item = self._data.get(key)
            if item is None:
                return -2
            return max(0, int(item[1] - time.monotonic()))

    async def ping(self) -> bool:
        return True

    async def close(self) -> None:
        async with self._lock:
            self._data.clear()


class RedisTTLStore(BaseTTLStore):
    """Production Redis 7 async TTL store."""

    backend_name = "redis"

    def __init__(self, redis_url: str) -> None:
        self._client = aioredis.from_url(redis_url, decode_responses=True)

    async def get_str(self, key: str) -> str | None:
        return await self._client.get(key)

    async def set_str(self, key: str, value: str, ttl: int) -> None:
        await self._client.setex(key, max(1, ttl), value)

    async def set_nx(self, key: str, value: str, ttl: int) -> bool:
        res = await self._client.set(key, value, ex=max(1, ttl), nx=True)
        return bool(res)

    async def delete(self, *keys: str) -> int:
        if not keys:
            return 0
        return int(await self._client.delete(*keys))

    async def ttl_remaining(self, key: str) -> int:
        return int(await self._client.ttl(key))

    async def ping(self) -> bool:
        try:
            return bool(await self._client.ping())
        except Exception:
            return False

    async def close(self) -> None:
        await self._client.aclose()


_ttl_store: BaseTTLStore | None = None


def init_ttl_store(force_backend: str | None = None) -> BaseTTLStore:
    global _ttl_store
    settings = get_settings()
    mode = (force_backend or settings.cache_backend).lower().strip()
    if mode == "redis":
        _ttl_store = RedisTTLStore(settings.redis_url)
    else:
        _ttl_store = MemoryTTLStore()
    return _ttl_store


def get_ttl_store() -> BaseTTLStore:
    if _ttl_store is None:
        return init_ttl_store()
    return _ttl_store


async def close_ttl_store() -> None:
    global _ttl_store
    if _ttl_store is not None:
        await _ttl_store.close()
        _ttl_store = None
