"""Caching: hits, per-user key scoping and invalidation after mutations."""
from tests.api_helpers import valid_payload


def test_second_read_is_served_from_cache(client, users, alice_headers, make_leave):
    make_leave(users["alice"])
    first = client.get("/api/leaves", headers=alice_headers)
    second = client.get("/api/leaves", headers=alice_headers)
    assert first.headers["X-Cache"] == "MISS"
    assert second.headers["X-Cache"] == "HIT"
    assert first.get_json() == second.get_json()


def test_create_invalidates_cached_list(client, users, alice_headers):
    assert client.get("/api/leaves", headers=alice_headers).get_json()["count"] == 0
    assert client.get("/api/leaves", headers=alice_headers).headers["X-Cache"] == "HIT"
    client.post("/api/leaves", json=valid_payload(), headers=alice_headers)
    fresh = client.get("/api/leaves", headers=alice_headers)
    assert fresh.headers["X-Cache"] == "MISS"
    assert fresh.get_json()["count"] == 1


def test_update_invalidates_cached_list(client, users, alice_headers, make_leave):
    leave_id = make_leave(users["alice"])
    client.get("/api/leaves", headers=alice_headers)
    client.patch(f"/api/leaves/{leave_id}", json={"reason": "Changed reason"}, headers=alice_headers)
    fresh = client.get("/api/leaves", headers=alice_headers)
    assert fresh.headers["X-Cache"] == "MISS"
    assert fresh.get_json()["items"][0]["reason"] == "Changed reason"


def test_admin_decision_refreshes_admin_and_employee_caches(client, users, alice_headers, admin_headers, make_leave):
    leave_id = make_leave(users["alice"])
    client.get("/api/leaves", headers=admin_headers)
    client.get("/api/leaves/summary", headers=alice_headers)
    assert client.get("/api/leaves", headers=admin_headers).headers["X-Cache"] == "HIT"

    client.patch(f"/api/leaves/{leave_id}/decision", json={"status": "Approved"}, headers=admin_headers)

    admin_view = client.get("/api/leaves", headers=admin_headers)
    alice_summary = client.get("/api/leaves/summary", headers=alice_headers)
    assert admin_view.headers["X-Cache"] == "MISS"
    assert admin_view.get_json()["items"][0]["status"] == "Approved"
    assert alice_summary.get_json()["counts"]["Approved"] == 1


def test_cache_is_scoped_per_employee(client, users, alice_headers, bob_headers, make_leave):
    make_leave(users["alice"])
    alice_first = client.get("/api/leaves", headers=alice_headers)  # cached for Alice
    bob_view = client.get("/api/leaves", headers=bob_headers)
    assert alice_first.get_json()["count"] == 1
    assert bob_view.headers["X-Cache"] == "MISS"  # Bob never reuses Alice's entry
    assert bob_view.get_json()["count"] == 0


def test_login_is_never_cached(client, users):
    from tests.api_helpers import login

    first = login(client, "alice@test.local")
    second = login(client, "alice@test.local")
    assert "X-Cache" not in first.headers
    assert first.headers["Cache-Control"] == "no-store"
    assert first.get_json()["access_token"] != "" and second.status_code == 200
