"""Role-based access control and record ownership, enforced by the API."""
import logging

from leave_api.extensions import db
from leave_api.models import LeaveRequest
from tests.api_helpers import valid_payload


def test_employee_sees_only_own_requests(client, users, alice_headers, make_leave):
    own = make_leave(users["alice"], offset=0)
    make_leave(users["bob"], offset=10)
    items = client.get("/api/leaves", headers=alice_headers).get_json()["items"]
    assert [item["id"] for item in items] == [own]
    assert all(item["employee_id"] == users["alice"] for item in items)


def test_employee_filter_by_employee_id_cannot_widen_scope(client, users, alice_headers, make_leave):
    make_leave(users["bob"])
    items = client.get(f"/api/leaves?employee_id={users['bob']}", headers=alice_headers).get_json()["items"]
    assert items == []


def test_employee_cannot_read_another_employees_request_by_id(client, users, alice_headers, make_leave, caplog):
    bobs = make_leave(users["bob"])
    with caplog.at_level(logging.WARNING, logger="leave_api"):
        response = client.get(f"/api/leaves/{bobs}", headers=alice_headers)
    assert response.status_code == 404  # existence is not revealed
    assert "Bob" not in response.get_data(as_text=True)
    assert any(getattr(r, "event", "") == "authz.ownership_denied" for r in caplog.records)


def test_employee_cannot_edit_or_cancel_another_employees_request(client, users, alice_headers, make_leave):
    bobs = make_leave(users["bob"])
    edit = client.patch(f"/api/leaves/{bobs}", json={"reason": "Hijacked"}, headers=alice_headers)
    cancel = client.delete(f"/api/leaves/{bobs}", headers=alice_headers)
    assert edit.status_code == cancel.status_code == 404
    stored = db.session.get(LeaveRequest, bobs)
    assert stored is not None and stored.reason == "Test reason"


def test_employee_cannot_approve_any_request(client, users, alice_headers, make_leave, caplog):
    own = make_leave(users["alice"])
    with caplog.at_level(logging.WARNING, logger="leave_api"):
        response = client.patch(f"/api/leaves/{own}/decision", json={"status": "Approved"}, headers=alice_headers)
    assert response.status_code == 403
    assert db.session.get(LeaveRequest, own).status == "Pending"
    assert any(getattr(r, "event", "") == "authz.denied" for r in caplog.records)


def test_employee_cannot_reject_another_employees_request(client, users, alice_headers, make_leave):
    bobs = make_leave(users["bob"])
    response = client.patch(f"/api/leaves/{bobs}/decision", json={"status": "Rejected"}, headers=alice_headers)
    assert response.status_code == 403
    assert db.session.get(LeaveRequest, bobs).status == "Pending"


def test_employee_cannot_list_employees(client, alice_headers):
    assert client.get("/api/employees", headers=alice_headers).status_code == 403


def test_admin_sees_all_requests(client, users, admin_headers, make_leave):
    ids = {make_leave(users["alice"]), make_leave(users["bob"], offset=10)}
    items = client.get("/api/leaves", headers=admin_headers).get_json()["items"]
    assert {item["id"] for item in items} == ids
    assert {item["employee_name"] for item in items} == {"Alice Employee", "Bob Employee"}


def test_admin_filters_by_status_employee_and_date(client, users, admin_headers, make_leave):
    a1 = make_leave(users["alice"], offset=0)
    make_leave(users["alice"], offset=40, status="Approved")
    make_leave(users["bob"], offset=0)
    by_status = client.get("/api/leaves?status=approved", headers=admin_headers).get_json()["items"]
    assert [i["status"] for i in by_status] == ["Approved"]
    by_emp = client.get(f"/api/leaves?employee_id={users['alice']}&status=Pending",
                        headers=admin_headers).get_json()["items"]
    assert [i["id"] for i in by_emp] == [a1]
    start = by_emp[0]["start_date"]
    by_date = client.get(f"/api/leaves?from_date={start}&to_date={start}", headers=admin_headers).get_json()
    assert by_date["count"] == 2


def test_admin_approves_pending_request_with_comment(client, users, admin_headers, make_leave):
    leave_id = make_leave(users["alice"])
    response = client.patch(f"/api/leaves/{leave_id}/decision",
                            json={"status": "Approved", "admin_comment": "  Enjoy  "}, headers=admin_headers)
    assert response.status_code == 200
    stored = db.session.get(LeaveRequest, leave_id)
    assert stored.status == "Approved"
    assert stored.admin_comment == "Enjoy"
    assert stored.decided_at is not None


def test_admin_rejects_pending_request(client, users, admin_headers, make_leave):
    leave_id = make_leave(users["bob"])
    response = client.patch(f"/api/leaves/{leave_id}/decision", json={"status": "Rejected"}, headers=admin_headers)
    assert response.status_code == 200
    assert db.session.get(LeaveRequest, leave_id).status == "Rejected"


def test_admin_cannot_change_a_decided_request(client, users, admin_headers, make_leave):
    leave_id = make_leave(users["alice"], status="Approved")
    response = client.patch(f"/api/leaves/{leave_id}/decision", json={"status": "Rejected"}, headers=admin_headers)
    assert response.status_code == 409
    assert db.session.get(LeaveRequest, leave_id).status == "Approved"


def test_invalid_decision_status_values_are_rejected(client, users, admin_headers, make_leave):
    leave_id = make_leave(users["alice"])
    for bad in ("Pending", "Maybe", "", None):
        response = client.patch(f"/api/leaves/{leave_id}/decision", json={"status": bad}, headers=admin_headers)
        assert response.status_code == 400, bad
    assert db.session.get(LeaveRequest, leave_id).status == "Pending"


def test_admin_cannot_create_or_edit_employee_requests(client, users, admin_headers, make_leave):
    leave_id = make_leave(users["alice"])
    assert client.post("/api/leaves", json=valid_payload(), headers=admin_headers).status_code == 403
    assert client.patch(f"/api/leaves/{leave_id}", json={"reason": "x" * 5},
                        headers=admin_headers).status_code == 403
    assert client.delete(f"/api/leaves/{leave_id}", headers=admin_headers).status_code == 403


def test_admin_views_employee_history(client, users, admin_headers, make_leave):
    make_leave(users["bob"], offset=0)
    make_leave(users["bob"], offset=10, status="Rejected")
    employees = client.get("/api/employees", headers=admin_headers).get_json()["items"]
    bob = next(e for e in employees if e["id"] == users["bob"])
    assert bob["request_count"] == 2
    history = client.get(f"/api/employees/{users['bob']}/leaves", headers=admin_headers).get_json()
    assert history["employee"]["full_name"] == "Bob Employee"
    assert history["count"] == 2


def test_responses_never_expose_password_hashes(client, users, admin_headers):
    text = client.get("/api/employees", headers=admin_headers).get_data(as_text=True)
    assert "password" not in text and "scrypt" not in text
