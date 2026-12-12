"""Authentication: login, token handling, expiry, logout."""
import logging
from datetime import timedelta

from flask_jwt_extended import create_access_token

from leave_api.extensions import db
from leave_api.models import Employee
from tests.api_helpers import TEST_PASSWORD, login


def test_valid_login_returns_token_and_minimal_user(client, users):
    response = login(client, "alice@test.local")
    assert response.status_code == 200
    body = response.get_json()
    assert body["token_type"] == "Bearer"
    assert body["access_token"].count(".") == 2  # JWT
    assert body["user"] == {"id": users["alice"], "full_name": "Alice Employee", "role": "Employee"}
    assert "password_hash" not in str(body)


def test_login_email_is_case_insensitive(client, users):
    assert login(client, "  ALICE@test.local ").status_code == 200


def test_invalid_password_is_rejected(client, users):
    response = login(client, "alice@test.local", "wrong-password")
    assert response.status_code == 401
    body = response.get_json()
    assert body["error"] == "Invalid email or password."
    assert "access_token" not in body


def test_unknown_email_gets_same_message_as_wrong_password(client, users):
    unknown = login(client, "nobody@test.local")
    wrong = login(client, "alice@test.local", "wrong-password")
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.get_json()["error"] == wrong.get_json()["error"]


def test_inactive_user_cannot_log_in(app, client, users):
    db.session.get(Employee, users["bob"]).is_active = False
    db.session.commit()
    assert login(client, "bob@test.local").status_code == 401


def test_login_requires_fields(client):
    response = client.post("/api/auth/login", json={"email": "not-an-email"})
    assert response.status_code == 400
    details = response.get_json()["details"]
    assert "email" in details and "password" in details


def test_login_rejects_non_json_body(client):
    response = client.post("/api/auth/login", data="email=a", content_type="text/plain")
    assert response.status_code == 400


def test_me_requires_token(client):
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert response.get_json()["code"] == "token_missing"


def test_me_returns_current_user(client, alice_headers):
    response = client.get("/api/auth/me", headers=alice_headers)
    assert response.status_code == 200
    assert response.get_json()["user"]["email"] == "alice@test.local"


def test_invalid_token_is_rejected(client):
    response = client.get("/api/leaves", headers={"Authorization": "Bearer not.a.jwt"})
    assert response.status_code == 401


def test_expired_token_is_rejected(app, client, users):
    token = create_access_token(identity=str(users["alice"]), expires_delta=timedelta(seconds=-1))
    response = client.get("/api/leaves", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.get_json()["code"] == "token_expired"


def test_logout_revokes_token(client, alice_headers):
    assert client.post("/api/auth/logout", headers=alice_headers).status_code == 200
    response = client.get("/api/auth/me", headers=alice_headers)
    assert response.status_code == 401
    assert response.get_json()["code"] == "token_revoked"


def test_login_logs_are_written_without_secrets(client, users, caplog):
    with caplog.at_level(logging.INFO, logger="leave_api"):
        ok = login(client, "alice@test.local")
        login(client, "alice@test.local", "wrong-password")
    events = [getattr(r, "event", None) for r in caplog.records]
    assert "auth.login_success" in events and "auth.login_failed" in events
    assert TEST_PASSWORD not in caplog.text
    assert "wrong-password" not in caplog.text
    assert ok.get_json()["access_token"] not in caplog.text
