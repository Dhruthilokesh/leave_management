"""JSON routes called by jQuery AJAX.

Each route calls the REST API server-side, attaching the token kept in the
server-side session, and relays a safe JSON response to the browser. The
token itself never reaches the browser.
"""
import logging

from flask import Blueprint, current_app, jsonify, request, session, url_for

from ..api_client import ApiUnavailable
from ..auth import TOKEN_KEY, USER_KEY, current_user, login_required_ajax
from ..logging_config import mask_email

bp = Blueprint("ajax", __name__, url_prefix="/ajax")
log = logging.getLogger("leave_client.ajax")

LIST_FILTERS = ("status", "employee_id", "from_date", "to_date")


def _api():
    return current_app.extensions["api_client"]


def _json_body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def _expired_response():
    session.clear()
    return jsonify({"error": "Your session has expired. Please log in again.", "code": "session_expired",
                    "redirect": url_for("pages.login", expired=1)}), 401


def _proxy(method, path, json=None, params=None):
    try:
        result = _api().request(method, path, token=session.get(TOKEN_KEY), json=json, params=params)
    except ApiUnavailable:
        log.error("API unavailable", extra={"event": "api.unavailable", "path": path})
        return jsonify({"error": "The leave service is unavailable. Try again shortly."}), 503
    if result.status == 401:
        log.info("API rejected token; clearing session",
                 extra={"event": "auth.token_rejected", "api_code": result.data.get("code")})
        return _expired_response()
    if result.status == 403:
        log.warning("API denied action", extra={"event": "authz.denied", "path": path,
                                                "user_id": (current_user() or {}).get("id")})
    response = jsonify(result.data)
    response.status_code = result.status
    if "X-Cache" in result.headers:  # surfaced for the caching demo
        response.headers["X-Cache"] = result.headers["X-Cache"]
    return response


@bp.post("/login")
def login():
    data = _json_body() or {}
    email, password = data.get("email"), data.get("password")
    if not isinstance(email, str) or not isinstance(password, str) or not email.strip() or not password:
        return jsonify({"error": "Enter your email and password.",
                        "details": {k: "This field is required." for k in ("email", "password")
                                    if not (isinstance(data.get(k), str) and data.get(k).strip())}}), 400
    try:
        result = _api().request("POST", "/api/auth/login", json={"email": email, "password": password})
    except ApiUnavailable:
        log.error("API unavailable during login", extra={"event": "api.unavailable"})
        return jsonify({"error": "The leave service is unavailable. Try again shortly."}), 503

    if not result.ok:
        log.warning("Login failed", extra={"event": "auth.login_failed", "email_masked": mask_email(email.strip())})
        message = result.data.get("error") or "Login failed."
        return jsonify({"error": message, "details": result.data.get("details")}), result.status

    user = result.data["user"]
    session.clear()
    if hasattr(current_app.session_interface, "regenerate"):
        current_app.session_interface.regenerate(session)  # prevent session fixation
    session.permanent = True
    session[TOKEN_KEY] = result.data["access_token"]  # server-side only
    session[USER_KEY] = {"id": user["id"], "full_name": user["full_name"], "role": user["role"]}
    log.info("Login succeeded", extra={"event": "auth.login_success", "user_id": user["id"], "role": user["role"]})
    target = url_for("pages.admin_dashboard") if user["role"] == "Admin" else url_for("pages.employee_dashboard")
    return jsonify({"message": f"Welcome, {user['full_name']}.", "user": session[USER_KEY], "redirect": target})


@bp.post("/logout")
def logout():
    token = session.get(TOKEN_KEY)
    user = current_user()
    if token:
        try:
            _api().request("POST", "/api/auth/logout", token=token)  # revoke on the API too
        except ApiUnavailable:
            pass
    session.clear()
    log.info("Logout", extra={"event": "auth.logout", "user_id": user["id"] if user else None})
    return jsonify({"message": "Logged out.", "redirect": url_for("pages.login", logged_out=1)})


@bp.get("/me")
@login_required_ajax
def me():
    return _proxy("GET", "/api/auth/me")


@bp.get("/leaves")
@login_required_ajax
def list_leaves():
    params = {k: request.args[k] for k in LIST_FILTERS if request.args.get(k)}
    return _proxy("GET", "/api/leaves", params=params)


@bp.get("/leaves/summary")
@login_required_ajax
def leave_summary():
    return _proxy("GET", "/api/leaves/summary")


@bp.post("/leaves")
@login_required_ajax
def create_leave():
    return _proxy("POST", "/api/leaves", json=_json_body() or {})


@bp.get("/leaves/<int:leave_id>")
@login_required_ajax
def get_leave(leave_id):
    return _proxy("GET", f"/api/leaves/{leave_id}")


@bp.patch("/leaves/<int:leave_id>")
@login_required_ajax
def update_leave(leave_id):
    return _proxy("PATCH", f"/api/leaves/{leave_id}", json=_json_body() or {})


@bp.delete("/leaves/<int:leave_id>")
@login_required_ajax
def cancel_leave(leave_id):
    return _proxy("DELETE", f"/api/leaves/{leave_id}")


@bp.patch("/leaves/<int:leave_id>/decision")
@login_required_ajax
def decide_leave(leave_id):
    return _proxy("PATCH", f"/api/leaves/{leave_id}/decision", json=_json_body() or {})


@bp.get("/employees")
@login_required_ajax
def list_employees():
    return _proxy("GET", "/api/employees")


@bp.get("/employees/<int:employee_id>/leaves")
@login_required_ajax
def employee_history(employee_id):
    return _proxy("GET", f"/api/employees/{employee_id}/leaves")
