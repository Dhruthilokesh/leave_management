"""Employee Leave Management - Client (UI) application factory."""
import logging
import os
import time
import uuid

from flask import Flask, g, jsonify, redirect, render_template, request, url_for
from flask_session import Session
from flask_wtf.csrf import CSRFError, CSRFProtect

from .api_client import ApiClient
from .config import build_config
from .logging_config import configure_logging
from .routes import register_blueprints

csrf = CSRFProtect()

CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


def create_app(config_name=None, overrides=None, api_transport=None):
    app = Flask(__name__, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)
    app.config.update(build_config(config_name, app.instance_path))
    if overrides:
        app.config.update(overrides)

    log = configure_logging(app, "leave_client")
    Session(app)
    csrf.init_app(app)
    app.extensions["api_client"] = ApiClient(app.config["API_BASE_URL"], app.config["API_TIMEOUT"],
                                             transport=api_transport)
    register_blueprints(app)
    _register_hooks(app)
    _register_errors(app)

    for name in app.config.get("_EPHEMERAL_SECRETS", []):
        log.warning(f"{name} not set; using a random per-process value (sessions reset on restart).",
                    extra={"event": "config.ephemeral_secret", "setting": name})
    log.info("Client application started", extra={
        "event": "app.startup", "env": app.config["APP_ENV"], "api_base_url": app.config["API_BASE_URL"],
        "session_cookie_secure": app.config["SESSION_COOKIE_SECURE"],
    })
    return app


def _register_hooks(app):
    access_log = logging.getLogger("leave_client.access")

    @app.before_request
    def start():
        g.request_id = uuid.uuid4().hex
        g.started = time.perf_counter()

    @app.after_request
    def finish(response):
        response.headers["X-Request-ID"] = g.get("request_id", "")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = CSP
        if not request.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
            access_log.info("request", extra={
                "event": "http.request", "method": request.method, "path": request.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - g.get("started", time.perf_counter())) * 1000, 1),
            })
        return response


def _wants_json():
    return request.path.startswith("/ajax/") or request.accept_mimetypes.best == "application/json"


def _register_errors(app):
    log = logging.getLogger("leave_client.errors")

    @app.errorhandler(CSRFError)
    def csrf_error(err):
        log.warning("CSRF validation failed", extra={"event": "security.csrf_failed", "path": request.path})
        if _wants_json():
            return jsonify({"error": "Your security token is missing or expired. Refresh the page and try again.",
                            "code": "csrf_failed"}), 400
        return redirect(url_for("pages.login"))

    @app.errorhandler(404)
    def not_found(_err):
        if _wants_json():
            return jsonify({"error": "Not found."}), 404
        return render_template("error.html", title="Page not found",
                               message="The page you asked for does not exist."), 404

    @app.errorhandler(405)
    def not_allowed(_err):
        return jsonify({"error": "Method not allowed."}), 405

    @app.errorhandler(Exception)
    def unexpected(err):
        from werkzeug.exceptions import HTTPException

        if isinstance(err, HTTPException):
            return err
        log.exception("Unhandled exception", extra={"event": "error.unhandled", "error_type": type(err).__name__})
        if _wants_json():
            return jsonify({"error": "Something went wrong. Please try again."}), 500
        return render_template("error.html", title="Something went wrong",
                               message="Please try again in a moment."), 500
