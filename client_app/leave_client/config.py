"""Configuration for the Client (UI) Flask application."""
import os
import secrets
from datetime import timedelta

from cachelib import FileSystemCache, SimpleCache


def _bool(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def build_config(env_name=None, instance_path="instance"):
    env_name = (env_name or os.environ.get("APP_ENV", "development")).lower()
    ephemeral = []
    secret_key = os.environ.get("CLIENT_SECRET_KEY") or os.environ.get("SECRET_KEY")
    if not secret_key:
        if env_name == "production":
            raise RuntimeError("CLIENT_SECRET_KEY must be set in production.")
        ephemeral.append("CLIENT_SECRET_KEY")
        secret_key = secrets.token_hex(32)

    lifetime = int(os.environ.get("SESSION_MINUTES", 30))
    cfg = {
        "APP_ENV": env_name,
        "TESTING": False,
        "DEBUG": env_name == "development" and _bool(os.environ.get("FLASK_DEBUG"), False),
        "SECRET_KEY": secret_key,
        "API_BASE_URL": os.environ.get("API_BASE_URL", "http://127.0.0.1:5000").rstrip("/"),
        "API_TIMEOUT": float(os.environ.get("API_TIMEOUT", 5)),
        # Server-side session (Flask-Session): the browser cookie only carries a
        # random session id; the API token lives on the server.
        "SESSION_TYPE": "cachelib",
        "SESSION_CACHELIB": FileSystemCache(
            cache_dir=os.path.join(instance_path, "flask_session"), threshold=500, mode=0o600),
        "SESSION_PERMANENT": True,
        "SESSION_KEY_PREFIX": "elms:",
        "PERMANENT_SESSION_LIFETIME": timedelta(minutes=lifetime),
        "SESSION_COOKIE_NAME": "elms_session",
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": _bool(os.environ.get("SESSION_COOKIE_SECURE"), env_name == "production"),
        # CSRF (Flask-WTF)
        "WTF_CSRF_ENABLED": True,
        "WTF_CSRF_TIME_LIMIT": lifetime * 60,
        # Logging
        "LOG_LEVEL": os.environ.get("LOG_LEVEL", "INFO").upper(),
        "LOG_DIR": os.environ.get("LOG_DIR", "logs"),
        "LOG_TO_FILE": _bool(os.environ.get("LOG_TO_FILE"), True),
        "LOG_MAX_BYTES": int(os.environ.get("LOG_MAX_BYTES", 1_000_000)),
        "LOG_BACKUP_COUNT": int(os.environ.get("LOG_BACKUP_COUNT", 5)),
    }
    if env_name == "testing":
        cfg.update(
            TESTING=True,
            SECRET_KEY="test-only-client-secret-key-not-for-production-0000",
            SESSION_CACHELIB=SimpleCache(),
            API_BASE_URL="http://api.test",
            LOG_TO_FILE=False,
            LOG_LEVEL="DEBUG",
        )
    cfg["_EPHEMERAL_SECRETS"] = ephemeral
    return cfg
