"""
Pluggable TTL Cache, Rate Limiter & Device Window-Transition Store.
Supports:
  - RedisTTLStore  (Production Redis 7)
  - MemoryTTLStore (Pure Windows zero-dependency dev with identical TTL/atomic semantics)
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
    async def get_str(self, key: str) -> str | None: ...

    @abstractmethod
    async def set_str(self, key: str, value: str, ttl: int) -> None: ...

    @abstractmethod
    async def set_nx(self, key: str, value: str, ttl: int) -> bool: ...

    @abstractmethod
    async def incr_with_ttl(self, key: str, ttl: int) -> tuple[int, int]:
        """Atomically increments counter; sets TTL on first creation. Returns (new_count, remaining_ttl)."""
        ...

    @abstractmethod
    async def delete(self, *keys: str) -> int: ...

    @abstractmethod
    async def ttl_remaining(self, key: str) -> int: ...

    @abstractmethod
    async def ping(self) -> bool: ...

    @abstractmethod
    async def close(self) -> None: ...

    # ---------- Domain Helpers ----------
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

        if existing_code:
            await self.delete(f"sg:bind_code:{existing_code}", rev_key)

        payload = json.dumps(
            {"device_id": device_id, "elder_name": elder_name, "created_at": int(time.time())},
            ensure_ascii=False,
        )
        for _ in range(40):
            code = f"{random.randint(100000, 999999)}"
            code_key = f"sg:bind_code:{code}"
            if await self.set_nx(code_key, payload, ttl_seconds):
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
        key = f"sg:rate:event:{device_id}:{package_name}:{event_type}"
        return await self.set_nx(key, "1", ttl_seconds)

    async def check_login_locked(self, username: str, max_attempts: int) -> tuple[bool, int]:
        key = f"sg:rate:login:{username.lower().strip()}"
        raw = await self.get_str(key)
        if raw and int(raw) >= max_attempts:
            return True, max(1, await self.ttl_remaining(key))
        return False, 0

    async def record_login_failure(self, username: str, lock_seconds: int) -> tuple[int, int]:
        return await self.incr_with_ttl(f"sg:rate:login:{username.lower().strip()}", lock_seconds)

    async def clear_login_failures(self, username: str) -> None:
        await self.delete(f"sg:rate:login:{username.lower().strip()}")

    async def check_and_record_bind_attempt(self, user_id: str, max_per_min: int) -> tuple[bool, int]:
        """Returns (allowed, retry_after_seconds)."""
        cnt, rem = await self.incr_with_ttl(f"sg:rate:bind_try:{user_id}", 60)
        if cnt > max_per_min:
            return False, max(1, rem)
        return True, 0

    async def push_window_transition(
        self,
        device_id: str,
        package_name: str,
        app_name: str,
        class_name: str,
        window_seconds: int = 12,
    ) -> list[dict[str, Any]]:
        """Maintains a backend 12s sliding window of recent foreground app transitions per elder device."""
        key = f"sg:win_hist:{device_id}"
        now = time.time()
        raw = await self.get_str(key)
        history: list[dict[str, Any]] = json.loads(raw) if raw else []
        history = [h for h in history if now - float(h.get("ts", 0)) <= window_seconds]

        if not history or history[-1].get("package_name") != package_name or history[-1].get("class_name") != class_name:
            history.append(
                {
                    "package_name": package_name,
                    "app_name": app_name or package_name,
                    "class_name": class_name or "",
                    "ts": now,
                }
            )
            history = history[-10:]

        await self.set_str(key, json.dumps(history, ensure_ascii=False), window_seconds + 5)
        return history


class MemoryTTLStore(BaseTTLStore):
    backend_name = "memory"

    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float]] = {}
        self._lock = asyncio.Lock()

    def _purge(self, key: str) -> None:
        item = self._data.get(key)
        if item is not None and item[1] <= time.monotonic():
            self._data.pop(key, None)

    async def get_str(self, key: str) -> str | None:
        async with self._lock:
            self._purge(key)
            item = self._data.get(key)
            return item[0] if item else None

    async def set_str(self, key: str, value: str, ttl: int) -> None:
        async with self._lock:
            self._data[key] = (value, time.monotonic() + max(1, ttl))

    async def set_nx(self, key: str, value: str, ttl: int) -> bool:
        async with self._lock:
            self._purge(key)
            if key in self._data:
                return False
            self._data[key] = (value, time.monotonic() + max(1, ttl))
            return True

    async def incr_with_ttl(self, key: str, ttl: int) -> tuple[int, int]:
        async with self._lock:
            self._purge(key)
            now = time.monotonic()
            item = self._data.get(key)
            if item is None:
                exp = now + max(1, ttl)
                self._data[key] = ("1", exp)
                return 1, max(1, ttl)
            new_val = int(item[0]) + 1
            self._data[key] = (str(new_val), item[1])
            return new_val, max(1, int(item[1] - now))

    async def delete(self, *keys: str) -> int:
        async with self._lock:
            removed = 0
            for k in keys:
                if self._data.pop(k, None) is not None:
                    removed += 1
            return removed

    async def ttl_remaining(self, key: str) -> int:
        async with self._lock:
            self._purge(key)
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
    backend_name = "redis"

    def __init__(self, redis_url: str) -> None:
        self._client = aioredis.from_url(redis_url, decode_responses=True)

    async def get_str(self, key: str) -> str | None:
        return await self._client.get(key)

    async def set_str(self, key: str, value: str, ttl: int) -> None:
        await self._client.setex(key, max(1, ttl), value)

    async def set_nx(self, key: str, value: str, ttl: int) -> bool:
        return bool(await self._client.set(key, value, ex=max(1, ttl), nx=True))

    async def incr_with_ttl(self, key: str, ttl: int) -> tuple[int, int]:
        val = int(await self._client.incr(key))
        if val == 1:
            await self._client.expire(key, max(1, ttl))
            return val, max(1, ttl)
        rem = int(await self._client.ttl(key))
        return val, max(1, rem)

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
    _ttl_store = RedisTTLStore(settings.redis_url) if mode == "redis" else MemoryTTLStore()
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
