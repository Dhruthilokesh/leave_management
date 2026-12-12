"""Leave request CRUD and validation through the REST API."""
from leave_api.extensions import db
from leave_api.models import LeaveRequest
from tests.api_helpers import valid_payload


def test_employee_creates_leave_request(client, users, alice_headers):
    response = client.post("/api/leaves", json=valid_payload(), headers=alice_headers)
    assert response.status_code == 201
    leave = response.get_json()["leave"]
    assert leave["status"] == "Pending"
    assert leave["employee_id"] == users["alice"]
    assert leave["days"] == 2
    assert response.headers["Location"].endswith(f"/api/leaves/{leave['id']}")
    stored = db.session.get(LeaveRequest, leave["id"])
    assert stored is not None and stored.reason == "Family function"


def test_employee_lists_and_retrieves_requests(client, users, alice_headers, make_leave):
    leave_id = make_leave(users["alice"])
    listing = client.get("/api/leaves", headers=alice_headers)
    assert listing.status_code == 200
    assert [item["id"] for item in listing.get_json()["items"]] == [leave_id]
    single = client.get(f"/api/leaves/{leave_id}", headers=alice_headers)
    assert single.status_code == 200
    assert single.get_json()["leave"]["employee_name"] == "Alice Employee"


def test_missing_fields_are_rejected(client, alice_headers):
    response = client.post("/api/leaves", json={}, headers=alice_headers)
    assert response.status_code == 400
    assert set(response.get_json()["details"]) == {"leave_type", "start_date", "end_date", "reason"}
    assert LeaveRequest.query.count() == 0


def test_end_date_before_start_date_is_rejected(client, alice_headers):
    payload = valid_payload(start_date="2026-12-20", end_date="2026-12-18")
    response = client.post("/api/leaves", json=payload, headers=alice_headers)
    assert response.status_code == 400
    assert "end_date" in response.get_json()["details"]
    assert LeaveRequest.query.count() == 0


def test_single_day_leave_is_valid(client, alice_headers):
    response = client.post("/api/leaves", json=valid_payload(length=1), headers=alice_headers)
    assert response.status_code == 201
    assert response.get_json()["leave"]["days"] == 1


def test_invalid_date_format_and_leave_type_are_rejected(client, alice_headers):
    payload = valid_payload(start_date="20-12-2026", leave_type="Holiday")
    response = client.post("/api/leaves", json=payload, headers=alice_headers)
    assert response.status_code == 400
    details = response.get_json()["details"]
    assert "start_date" in details and "leave_type" in details


def test_reason_too_short_is_rejected(client, alice_headers):
    response = client.post("/api/leaves", json=valid_payload(reason=" a "), headers=alice_headers)
    assert response.status_code == 400
    assert "reason" in response.get_json()["details"]


def test_employee_cannot_set_status_or_comment_on_create(client, alice_headers):
    payload = valid_payload(status="Approved", admin_comment="self-approved")
    response = client.post("/api/leaves", json=payload, headers=alice_headers)
    assert response.status_code == 400
    details = response.get_json()["details"]
    assert "status" in details and "admin_comment" in details
    assert LeaveRequest.query.count() == 0


def test_overlapping_request_is_rejected(client, users, alice_headers, make_leave):
    make_leave(users["alice"], offset=0, length=3)
    response = client.post("/api/leaves", json=valid_payload(offset=1), headers=alice_headers)
    assert response.status_code == 409


def test_employee_updates_pending_request(client, users, alice_headers, make_leave):
    leave_id = make_leave(users["alice"])
    response = client.patch(f"/api/leaves/{leave_id}", json={"reason": "Updated reason"}, headers=alice_headers)
    assert response.status_code == 200
    assert db.session.get(LeaveRequest, leave_id).reason == "Updated reason"


def test_put_requires_all_fields(client, users, alice_headers, make_leave):
    leave_id = make_leave(users["alice"])
    response = client.put(f"/api/leaves/{leave_id}", json={"reason": "Only reason"}, headers=alice_headers)
    assert response.status_code == 400
    full = client.put(f"/api/leaves/{leave_id}", json=valid_payload(leave_type="sick"), headers=alice_headers)
    assert full.status_code == 200
    assert full.get_json()["leave"]["leave_type"] == "Sick"  # normalised


def test_update_cannot_produce_invalid_range(client, users, alice_headers, make_leave):
    leave_id = make_leave(users["alice"], length=1)
    response = client.patch(f"/api/leaves/{leave_id}",
                            json={"end_date": "2000-01-01"}, headers=alice_headers)
    assert response.status_code == 400
    assert "end_date" in response.get_json()["details"]


def test_employee_cannot_change_status_through_update(client, users, alice_headers, make_leave):
    leave_id = make_leave(users["alice"])
    response = client.patch(f"/api/leaves/{leave_id}", json={"status": "Approved"}, headers=alice_headers)
    assert response.status_code == 400
    assert db.session.get(LeaveRequest, leave_id).status == "Pending"


def test_decided_request_cannot_be_edited_or_cancelled(client, users, alice_headers, make_leave):
    leave_id = make_leave(users["alice"], status="Approved")
    edit = client.patch(f"/api/leaves/{leave_id}", json={"reason": "Changed"}, headers=alice_headers)
    cancel = client.delete(f"/api/leaves/{leave_id}", headers=alice_headers)
    assert edit.status_code == cancel.status_code == 409
    assert db.session.get(LeaveRequest, leave_id).reason == "Test reason"


def test_employee_cancels_pending_request(client, users, alice_headers, make_leave):
    leave_id = make_leave(users["alice"])
    response = client.delete(f"/api/leaves/{leave_id}", headers=alice_headers)
    assert response.status_code == 200
    assert db.session.get(LeaveRequest, leave_id) is None


def test_unknown_leave_returns_404(client, alice_headers):
    assert client.get("/api/leaves/424242", headers=alice_headers).status_code == 404


def test_invalid_status_filter_is_rejected(client, alice_headers):
    response = client.get("/api/leaves?status=Archived", headers=alice_headers)
    assert response.status_code == 400


def test_unknown_route_returns_json_404(client):
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.is_json
