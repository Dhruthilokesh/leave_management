"""Shared pytest fixtures for the REST API.

Every test gets a brand-new app with an in-memory SQLite database and an
empty in-process cache, so tests are isolated and order-independent.
"""
from datetime import timedelta

import pytest

from leave_api import create_app
from leave_api.extensions import db as _db
from leave_api.models import ROLE_ADMIN, ROLE_EMPLOYEE, Employee, LeaveRequest
from tests.api_helpers import BASE_DATE, TEST_PASSWORD, login



@pytest.fixture
def app():
    app = create_app("testing")
    with app.app_context():
        _db.create_all()
        yield app
        _db.session.remove()
        _db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def db(app):
    return _db


def _make_user(name, email, role, active=True):
    user = Employee(full_name=name, email=email, role=role, is_active=active)
    user.set_password(TEST_PASSWORD)
    _db.session.add(user)
    _db.session.commit()
    return user


@pytest.fixture
def users(app):
    """Predictable test users: one admin and two employees."""
    admin = _make_user("Test Admin", "admin@test.local", ROLE_ADMIN)
    alice = _make_user("Alice Employee", "alice@test.local", ROLE_EMPLOYEE)
    bob = _make_user("Bob Employee", "bob@test.local", ROLE_EMPLOYEE)
    return {"admin": admin.id, "alice": alice.id, "bob": bob.id}


def _headers_for(client, email):
    response = login(client, email)
    assert response.status_code == 200, response.get_json()
    return {"Authorization": f"Bearer {response.get_json()['access_token']}"}


@pytest.fixture
def admin_headers(client, users):
    return _headers_for(client, "admin@test.local")


@pytest.fixture
def alice_headers(client, users):
    return _headers_for(client, "alice@test.local")


@pytest.fixture
def bob_headers(client, users):
    return _headers_for(client, "bob@test.local")


@pytest.fixture
def make_leave(app):
    """Factory that inserts a leave request directly into the test database."""

    def _make(employee_id, offset=0, length=2, status="Pending", leave_type="Casual", reason="Test reason"):
        leave = LeaveRequest(
            employee_id=employee_id,
            leave_type=leave_type,
            start_date=BASE_DATE + timedelta(days=offset),
            end_date=BASE_DATE + timedelta(days=offset + length - 1),
            reason=reason,
            status=status,
        )
        _db.session.add(leave)
        _db.session.commit()
        return leave.id

    return _make

