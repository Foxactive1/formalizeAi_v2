"""Rate limiting with privacy-preserving client keys and collision-safe Redis members."""
import hashlib
import logging
import time
import uuid
from collections import defaultdict
from functools import wraps

from flask import request, jsonify
from config import RATE_LIMIT_REQUESTS, RATE_LIMIT_PERIOD

log = logging.getLogger("formalizeai")

try:
    from cache import _redis_client
except ImportError:
    _redis_client = None

_limits = defaultdict(list)
_MAX_LOCAL_KEYS = 10000


def _client_key():
    """Use a stable digest; never persist or log raw API keys."""
    identity = request.headers.get("X-Api-Key") or request.remote_addr or "unknown"
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def _is_rate_limited_redis(key):
    try:
        now = time.time()
        redis_key = f"rl:{key}"
        member = f"{now:.6f}:{uuid.uuid4().hex}"
        script = """
        redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ARGV[1])
        local count = redis.call('ZCARD', KEYS[1])
        if count >= tonumber(ARGV[2]) then
            redis.call('EXPIRE', KEYS[1], tonumber(ARGV[3]))
            return 1
        end
        redis.call('ZADD', KEYS[1], ARGV[4], ARGV[5])
        redis.call('EXPIRE', KEYS[1], tonumber(ARGV[3]))
        return 0
        """
        return bool(_redis_client.eval(
            script, 1, redis_key, now - RATE_LIMIT_PERIOD,
            RATE_LIMIT_REQUESTS, max(1, int(RATE_LIMIT_PERIOD * 2)),
            now, member,
        ))
    except Exception:
        log.exception("Redis rate limit indisponível; fallback local aplicado.")
        return _is_rate_limited_memory(key)


def _is_rate_limited_memory(key):
    now = time.time()
    window_start = now - RATE_LIMIT_PERIOD
    if len(_limits) > _MAX_LOCAL_KEYS:
        for stale_key in list(_limits)[:max(1, len(_limits) - _MAX_LOCAL_KEYS)]:
            _limits.pop(stale_key, None)
    events = [stamp for stamp in _limits[key] if stamp > window_start]
    if len(events) >= RATE_LIMIT_REQUESTS:
        _limits[key] = events
        return True
    events.append(now)
    _limits[key] = events
    return False


def rate_limit(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        key = _client_key()
        blocked = _is_rate_limited_redis(key) if _redis_client else _is_rate_limited_memory(key)
        if blocked:
            log.warning("Rate limit excedido para cliente %s", key[:12])
            response = jsonify({
                "error": "Rate limit exceeded. Try again later.",
                "retry_after": RATE_LIMIT_PERIOD,
            })
            response.status_code = 429
            response.headers["Retry-After"] = str(RATE_LIMIT_PERIOD)
            return response
        return f(*args, **kwargs)
    return decorated
