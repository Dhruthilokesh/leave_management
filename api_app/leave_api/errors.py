"""Consistent JSON error responses. Stack traces stay in server logs only."""
import logging

from flask import jsonify
from werkzeug.exceptions import HTTPException

log = logging.getLogger("leave_api.errors")


class ApiError(Exception):
    """Expected, client-facing error with an HTTP status."""

    def __init__(self, status, message, code=None, details=None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code
        self.details = details


class ValidationError(ApiError):
    def __init__(self, details, message="Please correct the highlighted fields."):
        super().__init__(400, message, code="validation_error", details=details)


def error_response(status, message, code=None, details=None):
    body = {"error": message, "code": code or _default_code(status)}
    if details:
        body["details"] = details
    return jsonify(body), status


def _default_code(status):
    return {
        400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found",
        405: "method_not_allowed", 409: "conflict", 415: "unsupported_media_type",
        500: "server_error",
    }.get(status, "error")


def register_error_handlers(app):
    @app.errorhandler(ApiError)
    def handle_api_error(err):
        return error_response(err.status, err.message, err.code, err.details)

    @app.errorhandler(HTTPException)
    def handle_http_exception(err):
        messages = {
            400: "The request could not be understood.",
            404: "The requested resource was not found.",
            405: "This method is not allowed for this endpoint.",
        }
        return error_response(err.code or 500, messages.get(err.code, err.description or "Request failed."))

    @app.errorhandler(Exception)
    def handle_unexpected(err):
        # Full stack trace to the server log; generic message to the client.
        log.exception("Unhandled exception", extra={"event": "error.unhandled", "error_type": type(err).__name__})
        return error_response(500, "An unexpected error occurred. Please try again later.")
