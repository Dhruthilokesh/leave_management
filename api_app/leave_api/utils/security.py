"""JWT callbacks and role-based access decorators."""
import logging
import time
from functools import wraps

from flask import request
from flask_jwt_extended import current_user, get_jwt, verify_jwt_in_request

from ..errors import error_response
from ..extensions import cache, db
from ..models import Employee

log = logging.getLogger("leave_api.security")
BLOCKLIST_PREFIX = "jwt:revoked:"


def register_jwt_handlers(jwt):
    @jwt.user_lookup_loader
    def load_user(_header, data):
        try:
            user = db.session.get(Employee, int(data["sub"]))
        except (TypeError, ValueError):
            return None
        return user if user and user.is_active else None

    @jwt.token_in_blocklist_loader
    def is_revoked(_header, data):
        # Only the token id (jti) is stored, never the token itself.
        return bool(cache.get(BLOCKLIST_PREFIX + data["jti"]))

    @jwt.expired_token_loader
    def expired(_header, _data):
        log.info("Expired token rejected", extra={"event": "auth.token_expired", "path": request.path})
        return error_response(401, "Your session has expired. Please log in again.", "token_expired")

    @jwt.invalid_token_loader
    def invalid(_reason):
        log.warning("Invalid token rejected", extra={"event": "auth.token_invalid", "path": request.path})
        return error_response(401, "Invalid authentication token.", "token_invalid")

    @jwt.unauthorized_loader
    def missing(_reason):
        return error_response(401, "Authentication required.", "token_missing")

    @jwt.revoked_token_loader
    def revoked(_header, _data):
        return error_response(401, "This session has been logged out.", "token_revoked")

    @jwt.user_lookup_error_loader
    def user_lookup_error(_header, data):
        log.warning("Token for unknown/inactive user", extra={"event": "auth.user_invalid", "user_id": data.get("sub")})
        return error_response(401, "Authentication required.", "user_invalid")


def roles_required(*roles):
    """Require a valid JWT and one of the given roles (checked server-side)."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            verify_jwt_in_request()
            if current_user.role not in roles:
                log.warning(
                    "Role check denied",
                    extra={
                        "event": "authz.denied",
                        "actor_id": current_user.id,
                        "actor_role": current_user.role,
                        "required_roles": list(roles),
                        "method": request.method,
                        "path": request.path,
                    },
                )
                return error_response(403, "You do not have permission to perform this action.", "forbidden")
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def revoke_current_token():
    claims = get_jwt()

    remaining = max(int(claims["exp"] - time.time()), 1)
    cache.set(BLOCKLIST_PREFIX + claims["jti"], True, timeout=remaining)
