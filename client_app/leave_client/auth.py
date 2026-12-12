"""Session helpers and access decorators for client routes."""
from functools import wraps

from flask import jsonify, redirect, request, session, url_for

TOKEN_KEY = "api_token"
USER_KEY = "user"


def current_user():
    return session.get(USER_KEY)


def is_logged_in():
    return bool(session.get(TOKEN_KEY)) and bool(session.get(USER_KEY))


def login_required_page(role=None):
    """Protect HTML pages: redirect to login (or the user's own dashboard)."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not is_logged_in():
                return redirect(url_for("pages.login", next=request.path))
            if role and current_user()["role"] != role:
                return redirect(url_for("pages.home"))
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def login_required_ajax(fn):
    """Protect AJAX routes: JSON 401 the browser script turns into a redirect."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not is_logged_in():
            return jsonify({"error": "Please log in to continue.", "code": "not_authenticated",
                            "redirect": url_for("pages.login")}), 401
        return fn(*args, **kwargs)

    return wrapper
