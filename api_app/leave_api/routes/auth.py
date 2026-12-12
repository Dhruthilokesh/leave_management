"""Authentication endpoints: login (public), me and logout (authenticated)."""
import logging

from flask import Blueprint, current_app, jsonify
from flask_jwt_extended import create_access_token, current_user, jwt_required

from ..errors import error_response
from ..models import Employee
from ..logging_config import mask_email
from ..utils.security import revoke_current_token
from ..utils.validators import get_json_body, validate_login

bp = Blueprint("auth", __name__, url_prefix="/api/auth")
log = logging.getLogger("leave_api.auth")
INVALID_LOGIN = "Invalid email or password."


@bp.post("/login")
def login():
    email, password = validate_login(get_json_body())
    user = Employee.query.filter_by(email=email).first()
    # Same message for unknown email, wrong password and inactive account
    # so the API does not reveal which accounts exist.
    if user is None or not user.check_password(password) or not user.is_active:
        log.warning("Login failed", extra={"event": "auth.login_failed", "email_masked": mask_email(email)})
        return error_response(401, INVALID_LOGIN, "invalid_credentials")

    token = create_access_token(identity=str(user.id), additional_claims={"role": user.role})
    expires = current_app.config["JWT_ACCESS_TOKEN_EXPIRES"]
    log.info("Login succeeded", extra={"event": "auth.login_success", "user_id": user.id, "role": user.role})
    response = jsonify({
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": int(expires.total_seconds()),
        "user": {"id": user.id, "full_name": user.full_name, "role": user.role},
    })
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/me")
@jwt_required()
def me():
    return jsonify({"user": current_user.to_dict()})


@bp.post("/logout")
@jwt_required()
def logout():
    revoke_current_token()
    log.info("Logout", extra={"event": "auth.logout", "user_id": current_user.id})
    return jsonify({"message": "Logged out."})
