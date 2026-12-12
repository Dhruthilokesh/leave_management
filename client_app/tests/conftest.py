"""Fixtures for the Client app.

The client normally calls the API over HTTP. In tests we inject a transport
that routes those calls into a real, in-process API app (with its own
isolated in-memory database), so no development server has to be started and
nothing about the API is mocked.
"""
import re

import pytest

from leave_api import create_app as create_api_app
from leave_api.extensions import db as api_db
from leave_api.models import ROLE_ADMIN, ROLE_EMPLOYEE, Employee
from leave_client import create_app as create_client_app

CLIENT_TEST_PASSWORD = "Client-Test#123"
CSRF_RE = re.compile(r'name="csrf-token" content="([^"]+)"')


@pytest.fixture
def api_app():
    app = create_api_app("testing")
    with app.app_context():
        api_db.create_all()
        for name, email, role in (("Test Admin", "admin@test.local", ROLE_ADMIN),
                                  ("Alice Employee", "alice@test.local", ROLE_EMPLOYEE),
                                  ("Bob Employee", "bob@test.local", ROLE_EMPLOYEE)):
            user = Employee(full_name=name, email=email, role=role)
            user.set_password(CLIENT_TEST_PASSWORD)
            api_db.session.add(user)
        api_db.session.commit()
        yield app
        api_db.session.remove()
        api_db.drop_all()


@pytest.fixture
def api_transport(api_app):
    api_client = api_app.test_client()

    def transport(method, path, headers, json, params):
        response = api_client.open(path, method=method, headers=headers, json=json, query_string=params)
        return response.status_code, response.get_json(silent=True) or {}, dict(response.headers)

    return transport


@pytest.fixture
def client_app(api_transport):
    return create_client_app("testing", api_transport=api_transport)


@pytest.fixture
def client(client_app):
    return client_app.test_client()


@pytest.fixture
def get_csrf():
    def _get(client):
        page = client.get("/login").get_data(as_text=True)
        if "csrf-token" not in page:  # already logged in -> read from dashboard
            page = client.get("/", follow_redirects=True).get_data(as_text=True)
        return CSRF_RE.search(page).group(1)

    return _get


@pytest.fixture
def login_as(get_csrf):
    def _login(client, email, password=CLIENT_TEST_PASSWORD):
        token = get_csrf(client)
        return client.post("/ajax/login", json={"email": email, "password": password},
                           headers={"X-CSRFToken": token})

    return _login


@pytest.fixture
def ajax(get_csrf):
    """Call a client AJAX route the way jQuery does (JSON + CSRF header)."""

    def _call(client, method, url, json=None):
        headers = {"X-CSRFToken": get_csrf(client)} if method.upper() not in ("GET", "HEAD") else {}
        return client.open(url, method=method, json=json, headers=headers)

    return _call
