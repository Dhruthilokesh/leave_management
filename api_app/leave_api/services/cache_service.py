"""Read-through cache for leave lists and dashboard summaries.

Design
------
* Keys are scoped per role/user: ``leaves:v<version>:<kind>:admin:<hash>`` or
  ``leaves:v<version>:<kind>:employee:<id>:<hash>``. An employee can never be
  served another employee's cached data because their id is part of the key.
* Invalidation uses a *version stamp*: every create / update / cancel /
  approve / reject bumps ``leaves:version``. All older keys stop being read
  immediately and expire on their own after the TTL.
* TTL: ``LEAVE_CACHE_TTL`` seconds (default 60).
* Login responses, tokens and other auth data are never cached.
"""
import hashlib
import json
import logging
import time

from flask import current_app

from ..extensions import cache

log = logging.getLogger("leave_api.cache")
VERSION_KEY = "leaves:version"


def _current_version():
    version = cache.get(VERSION_KEY)
    if version is None:
        version = time.time_ns()
        cache.set(VERSION_KEY, version, timeout=0)  # 0 = no expiry
    return version


def build_key(kind, user, params=None):
    scope = "admin" if user.is_admin else f"employee:{user.id}"
    encoded = json.dumps(params or {}, sort_keys=True, default=str)
    digest = hashlib.sha256(encoded.encode()).hexdigest()[:16]
    return f"leaves:v{_current_version()}:{kind}:{scope}:{digest}"


def get_or_load(kind, user, params, loader):
    """Return ``(data, hit)``; ``loader()`` runs only on a cache miss."""
    key = build_key(kind, user, params)
    data = cache.get(key)
    if data is not None:
        log.info("Cache hit", extra={"event": "cache.hit", "cache_kind": kind, "actor_id": user.id})
        return data, True
    data = loader()
    cache.set(key, data, timeout=current_app.config["LEAVE_CACHE_TTL"])
    log.info("Cache miss - loaded from database",
             extra={"event": "cache.miss", "cache_kind": kind, "actor_id": user.id})
    return data, False


def invalidate_leaves(reason, leave_id=None):
    new_version = max(time.time_ns(), (cache.get(VERSION_KEY) or 0) + 1)
    cache.set(VERSION_KEY, new_version, timeout=0)
    log.info("Leave cache invalidated",
             extra={"event": "cache.invalidated", "reason": reason, "leave_id": leave_id})
