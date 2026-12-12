"""HTML page routes. Data is loaded afterwards through the /ajax routes."""
import logging

from flask import Blueprint, current_app, redirect, render_template, request, session, url_for

from ..auth import current_user, is_logged_in, login_required_page, TOKEN_KEY

bp = Blueprint("pages", __name__)
log = logging.getLogger("leave_client.pages")


def _home_for(user):
    return url_for("pages.admin_dashboard") if user and user["role"] == "Admin" else url_for("pages.employee_dashboard")


@bp.get("/")
def home():
    if not is_logged_in():
        return redirect(url_for("pages.login"))
    return redirect(_home_for(current_user()))


@bp.get("/login")
def login():
    if is_logged_in():
        return redirect(_home_for(current_user()))
    notice = None
    if request.args.get("expired"):
        notice = "Your session has expired. Please log in again."
    elif request.args.get("logged_out"):
        notice = "You have been logged out."
    return render_template("login.html", notice=notice)


@bp.get("/dashboard")
@login_required_page(role="Employee")
def employee_dashboard():
    return render_template("employee_dashboard.html", user=current_user())


@bp.get("/admin")
@login_required_page(role="Admin")
def admin_dashboard():
    return render_template("admin_dashboard.html", user=current_user())


@bp.post("/logout")
def logout():
    """Non-JavaScript fallback for logout (CSRF-protected form post)."""
    token = session.get(TOKEN_KEY)
    if token:
        try:
            current_app.extensions["api_client"].request("POST", "/api/auth/logout", token=token)
        except Exception:  # API down: still clear the local session
            pass
    user = current_user()
    session.clear()
    log.info("Logout", extra={"event": "auth.logout", "user_id": user["id"] if user else None})
    return redirect(url_for("pages.login", logged_out=1))
