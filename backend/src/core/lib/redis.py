"""Redis cache for this app.

Redis is never the source of truth: every helper degrades to a miss / no-op
on failure (logged as a warning), so a Redis outage costs latency, not
correctness -- callers fall back to PostgreSQL or the upstream API.

Keys are namespaced `<app_code>:<app_env>:...` by `cache_key()` because the
same Redis may be shared by other apps and environments. Add one
key-builder function per cached thing at the bottom of this file so the key
layout lives in one place (its name segment goes in `REDIS` in
`src/core/artifacts/constants/default.py`).
"""

import json
from functools import lru_cache
from typing import Any

from redis.asyncio import Redis

from src.core.artifacts.constants.default import REDIS
from src.core.config import get_settings
from src.core.utils.metering import Meter


@lru_cache
def get_redis() -> Redis:
    """Process-wide client; the connection itself is lazy."""
    m = Meter(REDIS.METER_GET_REDIS)
    try:
        return Redis.from_url(get_settings().redis_url, decode_responses=True)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def cache_key(*parts: object) -> str:
    settings = get_settings()
    return REDIS.KEY_SEPARATOR.join([settings.app_code.lower(), settings.app_env.lower(), *map(str, parts)])


async def ping() -> bool:
    m = Meter(REDIS.METER_PING)
    try:
        return bool(await get_redis().ping())
    except Exception as exc:
        m.warn(exc)
        return False
    finally:
        m.done()


async def cache_get(key: str) -> Any | None:
    """JSON value, or None on miss / any Redis failure."""
    m = Meter(REDIS.METER_CACHE_GET)
    try:
        value = await get_redis().get(key)
        return json.loads(value) if value is not None else None
    except Exception as exc:
        m.warn(exc)
        return None
    finally:
        m.done()


async def cache_set(key: str, value: Any, ttl_seconds: int) -> bool:
    m = Meter(REDIS.METER_CACHE_SET)
    try:
        return bool(await get_redis().set(key, json.dumps(value, default=str), ex=ttl_seconds))
    except Exception as exc:
        m.warn(exc)
        return False
    finally:
        m.done()


async def cache_delete(*keys: str) -> int:
    m = Meter(REDIS.METER_CACHE_DELETE)
    try:
        return await get_redis().delete(*keys) if keys else 0
    except Exception as exc:
        m.warn(exc)
        return 0
    finally:
        m.done()


async def cache_delete_pattern(pattern: str) -> int:
    """Delete every key matching a glob. Uses SCAN (non-blocking), so it is safe
    on a shared Redis, but it is still O(keyspace) -- not for hot paths."""
    m = Meter(REDIS.METER_CACHE_DELETE_PATTERN)
    try:
        keys = [key async for key in get_redis().scan_iter(match=pattern, count=REDIS.SCAN_COUNT)]
        return await get_redis().delete(*keys) if keys else 0
    except Exception as exc:
        m.warn(exc)
        return 0
    finally:
        m.done()


async def close_redis() -> None:
    m = Meter(REDIS.METER_CLOSE)
    try:
        await get_redis().aclose()
    except Exception as exc:
        m.warn(exc)
    finally:
        get_redis.cache_clear()
        m.done()


# ── Key builders ────────────────────────────────────────────────────────────
# One function per cached thing, e.g. (with ORDER_KEY = "order" in REDIS):
#
#   def order_key(order_id: int) -> str:
#       return cache_key(REDIS.ORDER_KEY, order_id)


async def hit(key: str, window_seconds: int) -> int:
    """Count one event under `key`, expiring `window_seconds` after the first. Returns the count so
    far; 0 when Redis is unreachable (a Redis outage must not lock everyone out)."""
    m = Meter(REDIS.METER_HIT)
    try:
        client = get_redis()
        total = int(await client.incr(key))
        if total == 1:
            await client.expire(key, window_seconds)
        return total
    except Exception as exc:
        m.warn(exc)
        return 0
    finally:
        m.done()


async def hits(key: str) -> int:
    """Events counted under `key` so far; 0 when none, or when Redis is unreachable."""
    m = Meter(REDIS.METER_HITS)
    try:
        value = await get_redis().get(key)
        return int(value) if value else 0
    except Exception as exc:
        m.warn(exc)
        return 0
    finally:
        m.done()
