"""Client application: protected routes, AJAX login/logout, server-side
session, CSRF, and relaying of API authorization and validation results."""
from datetime import date, timedelta

from leave_api.extensions import db as api_db
from leave_api.models import LeaveRequest

START = (date.today() + timedelta(days=45)).isoformat()
END = (date.today() + timedelta(days=46)).isoformat()
LEAVE = {"leave_type": "Casual", "start_date": START, "end_date": END, "reason": "Wedding in family"}


def test_protected_page_redirects_to_login_when_unauthenticated(client):
    response = client.get("/dashboard")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_protected_ajax_route_returns_401_json_when_unauthenticated(client):
    response = client.get("/ajax/leaves")
    assert response.status_code == 401
    assert response.get_json()["redirect"] == "/login"


def test_login_page_renders_with_csrf_token_and_security_headers(client):
    response = client.get("/login")
    assert response.status_code == 200
    assert 'name="csrf-token"' in response.get_data(as_text=True)
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["X-Frame-Options"] == "DENY"


def test_valid_login_stores_token_only_in_server_side_session(client, login_as):
    response = login_as(client, "alice@test.local")
    assert response.status_code == 200
    body = response.get_json()
    assert body["redirect"] == "/dashboard"
    assert body["user"]["role"] == "Employee"
    assert "access_token" not in response.get_data(as_text=True)  # never sent to the browser

    with client.session_transaction() as sess:
        assert sess["api_token"].count(".") == 2  # JWT kept on the server
        assert sess["user"]["full_name"] == "Alice Employee"

    cookie = client.get_cookie("elms_session")
    assert cookie is not None and cookie.http_only
    assert "eyJ" not in cookie.value  # cookie holds only an opaque session id


def test_invalid_login_is_rejected_and_not_authenticated(client, login_as):
    response = login_as(client, "alice@test.local", "wrong-password")
    assert response.status_code == 401
    assert response.get_json()["error"] == "Invalid email or password."
    with client.session_transaction() as sess:
        assert "api_token" not in sess
    assert client.get("/dashboard").status_code == 302


def test_login_without_csrf_token_is_rejected(client):
    response = client.post("/ajax/login", json={"email": "alice@test.local", "password": "x"})
    assert response.status_code == 400
    assert response.get_json()["code"] == "csrf_failed"


def test_authenticated_employee_page_and_ajax_list(client, login_as):
    login_as(client, "alice@test.local")
    page = client.get("/dashboard")
    assert page.status_code == 200
    assert "Hello, Alice" in page.get_data(as_text=True)
    listing = client.get("/ajax/leaves")
    assert listing.status_code == 200
    assert listing.get_json()["items"] == []


def test_employee_creates_leave_through_ajax_and_it_is_stored(client, api_app, login_as, ajax):
    login_as(client, "alice@test.local")
    created = ajax(client, "POST", "/ajax/leaves", LEAVE)
    assert created.status_code == 201
    leave_id = created.get_json()["leave"]["id"]
    with api_app.app_context():
        assert api_db.session.get(LeaveRequest, leave_id).reason == "Wedding in family"
    items = client.get("/ajax/leaves").get_json()["items"]
    assert [i["id"] for i in items] == [leave_id]


def test_ajax_relays_api_validation_errors(client, login_as, ajax):
    login_as(client, "alice@test.local")
    response = ajax(client, "POST", "/ajax/leaves", {**LEAVE, "end_date": "2000-01-01"})
    assert response.status_code == 400
    assert "end_date" in response.get_json()["details"]


def test_state_changing_ajax_requires_csrf(client, login_as):
    login_as(client, "alice@test.local")
    response = client.post("/ajax/leaves", json=LEAVE)  # no X-CSRFToken header
    assert response.status_code == 400


def test_employee_is_kept_out_of_admin_ui_and_api_denies_decisions(client, login_as, ajax):
    login_as(client, "alice@test.local")
    own = ajax(client, "POST", "/ajax/leaves", LEAVE).get_json()["leave"]["id"]
    assert client.get("/admin").headers["Location"].endswith("/")
    denied = ajax(client, "PATCH", f"/ajax/leaves/{own}/decision", {"status": "Approved"})
    assert denied.status_code == 403  # enforced by the API, not just hidden in the UI
    assert client.get(f"/ajax/leaves/{own}").get_json()["leave"]["status"] == "Pending"


def test_admin_dashboard_and_decision_through_ajax(client_app, client, login_as, ajax):
    login_as(client, "alice@test.local")
    leave_id = ajax(client, "POST", "/ajax/leaves", LEAVE).get_json()["leave"]["id"]
    ajax(client, "POST", "/ajax/logout")

    admin = client_app.test_client()
    assert login_as(admin, "admin@test.local").get_json()["redirect"] == "/admin"
    assert admin.get("/admin").status_code == 200
    decided = ajax(admin, "PATCH", f"/ajax/leaves/{leave_id}/decision",
                   {"status": "Rejected", "admin_comment": "Team short-staffed"})
    assert decided.status_code == 200
    assert decided.get_json()["leave"]["status"] == "Rejected"


def test_logout_clears_session_and_blocks_protected_routes(client, login_as, ajax):
    login_as(client, "alice@test.local")
    response = ajax(client, "POST", "/ajax/logout")
    assert response.status_code == 200
    with client.session_transaction() as sess:
        assert "api_token" not in sess and "user" not in sess
    assert client.get("/dashboard").status_code == 302
    assert client.get("/ajax/leaves").status_code == 401


def test_expired_api_token_returns_controlled_401_and_clears_session(client, login_as):
    login_as(client, "alice@test.local")
    with client.session_transaction() as sess:
        sess["api_token"] = "expired.or.invalid"
    response = client.get("/ajax/leaves")
    assert response.status_code == 401
    assert "/login?expired=1" in response.get_json()["redirect"]
    with client.session_transaction() as sess:
        assert "api_token" not in sess


def test_api_outage_returns_503_with_safe_message(client_app, client, login_as):
    from leave_client.api_client import ApiUnavailable

    login_as(client, "alice@test.local")

    def broken(*_args, **_kwargs):
        raise ApiUnavailable("connection refused")

    client_app.extensions["api_client"]._transport = broken
    response = client.get("/ajax/leaves")
    assert response.status_code == 503
    assert "unavailable" in response.get_json()["error"]
