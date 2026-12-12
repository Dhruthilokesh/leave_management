"""Configuration for the Leave Management REST API.

All secrets come from environment variables (or a local, git-ignored ``.env``
file). Nothing secret is hard-coded here.
"""
import os
import secrets
from datetime import timedelta


def _bool(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _int(name, default):
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def build_config(env_name=None):
    """Build a config dict for the given environment.

    Environments: ``development`` (default), ``testing`` and ``production``.
    Values are read at call time so ``.env`` files loaded at startup apply.
    """
    env_name = (env_name or os.environ.get("APP_ENV", "development")).lower()
    ephemeral = []

    def secret(name):
        value = os.environ.get(name)
        if value:
            return value
        if env_name == "production":
            raise RuntimeError(f"{name} must be set in production.")
        # Development convenience: a random per-process secret (never committed).
        ephemeral.append(name)
        return secrets.token_hex(32)

    cache_ttl = _int("LEAVE_CACHE_TTL", 60)
    cfg = {
        "APP_ENV": env_name,
        "DEBUG": env_name == "development" and _bool(os.environ.get("FLASK_DEBUG"), False),
        "TESTING": False,
        "SECRET_KEY": None,
        "JWT_SECRET_KEY": None,
        "SQLALCHEMY_DATABASE_URI": os.environ.get("DATABASE_URL"),  # None -> SQLite in instance/
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "JSON_SORT_KEYS": False,
        # JWT: header-based bearer tokens only, short-lived.
        "JWT_TOKEN_LOCATION": ["headers"],
        "JWT_ACCESS_TOKEN_EXPIRES": timedelta(minutes=_int("JWT_EXPIRES_MINUTES", 30)),
        "JWT_ALGORITHM": "HS256",
        # Caching (Flask-Caching). SimpleCache is in-process; see README for production.
        "CACHE_TYPE": os.environ.get("CACHE_TYPE", "SimpleCache"),
        "CACHE_DEFAULT_TIMEOUT": cache_ttl,
        "CACHE_THRESHOLD": 1000,
        "LEAVE_CACHE_TTL": cache_ttl,
        # Logging
        "LOG_LEVEL": os.environ.get("LOG_LEVEL", "INFO").upper(),
        "LOG_DIR": os.environ.get("LOG_DIR", "logs"),
        "LOG_TO_FILE": _bool(os.environ.get("LOG_TO_FILE"), True),
        "LOG_MAX_BYTES": _int("LOG_MAX_BYTES", 1_000_000),
        "LOG_BACKUP_COUNT": _int("LOG_BACKUP_COUNT", 5),
    }

    if env_name == "testing":
        cfg.update(
            TESTING=True,
            DEBUG=False,
            SECRET_KEY="test-only-secret-key-not-for-production-use-000000",
            JWT_SECRET_KEY="test-only-jwt-secret-key-not-for-production-use-0000",
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",  # isolated, throw-away DB
            CACHE_TYPE="SimpleCache",
            LEAVE_CACHE_TTL=60,
            LOG_TO_FILE=False,
            LOG_LEVEL="DEBUG",
        )
    else:
        cfg["SECRET_KEY"] = secret("SECRET_KEY")
        cfg["JWT_SECRET_KEY"] = secret("JWT_SECRET_KEY")

    cfg["_EPHEMERAL_SECRETS"] = ephemeral
    return cfg
