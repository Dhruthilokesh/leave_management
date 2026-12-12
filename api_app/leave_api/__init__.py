"""Employee Leave Management - REST API application factory."""
import logging
import os
import re
import time
import uuid

from flask import Flask, g, request
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

from .cli import register_cli
from .config import build_config
from .errors import register_error_handlers
from .extensions import cache, db, jwt, migrate
from .logging_config import configure_logging
from .routes import register_blueprints
from .utils.security import register_jwt_handlers

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9\-]{8,64}$")


def create_app(config_name=None, overrides=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.update(build_config(config_name))
    if overrides:
        app.config.update(overrides)
    os.makedirs(app.instance_path, exist_ok=True)
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        db_path = os.path.join(app.instance_path, "leave_management.db")
        app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"

    log = configure_logging(app, "leave_api")
    db.init_app(app)
    migrate.init_app(app, db, directory=os.path.join(os.path.dirname(app.root_path), "migrations"))
    jwt.init_app(app)
    cache.init_app(app)
    register_jwt_handlers(jwt)
    register_error_handlers(app)
    register_blueprints(app)
    register_cli(app)
    _register_request_hooks(app)

    for name in app.config.get("_EPHEMERAL_SECRETS", []):
        log.warning(f"{name} not set; using a random per-process value (tokens reset on restart).",
                    extra={"event": "config.ephemeral_secret", "setting": name})
    log.info("API application started", extra={
        "event": "app.startup",
        "env": app.config["APP_ENV"],
        "database": app.config["SQLALCHEMY_DATABASE_URI"].split("://")[0],
        "cache_type": app.config["CACHE_TYPE"],
        "cache_ttl_seconds": app.config["LEAVE_CACHE_TTL"],
        "jwt_expires_minutes": int(app.config["JWT_ACCESS_TOKEN_EXPIRES"].total_seconds() // 60),
    })
    return app


def _register_request_hooks(app):
    access_log = logging.getLogger("leave_api.access")

    @app.before_request
    def start_request():
        incoming = request.headers.get("X-Request-ID", "")
        g.request_id = incoming if _REQUEST_ID_RE.match(incoming) else uuid.uuid4().hex
        g.started = time.perf_counter()

    @app.after_request
    def finish_request(response):
        response.headers["X-Request-ID"] = g.get("request_id", "")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers.setdefault("Cache-Control", "no-store")
        user_id = None
        try:
            verify_jwt_in_request(optional=True)
            user_id = get_jwt_identity()
        except Exception:  # invalid/expired tokens are already handled by the endpoint
            pass
        access_log.info("request", extra={
            "event": "http.request",
            "method": request.method,
            "path": request.path,
            "status": response.status_code,
            "duration_ms": round((time.perf_counter() - g.get("started", time.perf_counter())) * 1000, 1),
            "user_id": user_id,
        })
        return response
