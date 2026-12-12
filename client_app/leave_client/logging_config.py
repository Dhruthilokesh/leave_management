"""Structured (JSON) logging with secret redaction and rotating files (client app)."""
import json
import logging
import os
import re
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler

from flask import g, has_request_context

SENSITIVE_KEYS = {
    "password", "password_hash", "new_password", "token", "access_token",
    "refresh_token", "authorization", "secret_key", "jwt_secret_key", "jwt",
    "cookie", "session", "csrf_token",
}
_JWT_RE = re.compile(r"eyJ[\w-]+\.[\w-]+\.[\w-]+")
_BEARER_RE = re.compile(r"(?i)bearer\s+[\w\-.~+/]+=*")
_RESERVED = set(vars(logging.LogRecord("x", 0, "x", 0, "x", None, None))) | {"message", "asctime"}


def redact(value):
    """Recursively mask sensitive keys and token-looking strings."""
    if isinstance(value, dict):
        return {
            k: "[REDACTED]" if str(k).lower() in SENSITIVE_KEYS else redact(v)
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return _BEARER_RE.sub("Bearer [REDACTED]", _JWT_RE.sub("[REDACTED_JWT]", value))
    return value


def mask_email(email):
    """'jane.doe@corp.com' -> 'ja***@corp.com' (non-sensitive identifier for failed logins)."""
    if not isinstance(email, str) or "@" not in email:
        return "[invalid]"
    local, _, domain = email.partition("@")
    return f"{local[:2]}***@{domain[:100]}"


class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in _RESERVED and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(redact(payload), default=str)


class RequestContextFilter(logging.Filter):
    def filter(self, record):
        if has_request_context() and not hasattr(record, "request_id"):
            record.request_id = getattr(g, "request_id", None)
        return True


def configure_logging(app, name):
    logger = logging.getLogger(name)
    logger.setLevel(app.config.get("LOG_LEVEL", "INFO"))
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    if app.config.get("TESTING"):
        # Let pytest's caplog capture records via the root logger.
        logger.propagate = True
        logger.addFilter(RequestContextFilter())
        return logger

    logger.propagate = False
    formatter = JsonFormatter()
    context_filter = RequestContextFilter()

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.addFilter(context_filter)
    logger.addHandler(console)

    if app.config.get("LOG_TO_FILE"):
        log_dir = app.config.get("LOG_DIR", "logs")
        os.makedirs(log_dir, exist_ok=True)
        file_handler = RotatingFileHandler(
            os.path.join(log_dir, f"{name}.log"),
            maxBytes=app.config.get("LOG_MAX_BYTES", 1_000_000),
            backupCount=app.config.get("LOG_BACKUP_COUNT", 5),
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.addFilter(context_filter)
        logger.addHandler(file_handler)
    return logger
