"""Database design: tables, relationship in both directions, constraints, hashing."""
from datetime import date

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from leave_api.models import Employee, LeaveRequest
from tests.api_helpers import TEST_PASSWORD


def test_both_tables_are_created_with_foreign_key(db):
    inspector = inspect(db.engine)
    assert {"employees", "leave_requests"} <= set(inspector.get_table_names())
    fks = inspector.get_foreign_keys("leave_requests")
    assert fks[0]["referred_table"] == "employees"
    assert fks[0]["constrained_columns"] == ["employee_id"]


def test_relationship_works_in_both_directions(db, users, make_leave):
    leave_id = make_leave(users["alice"])
    alice = db.session.get(Employee, users["alice"])
    leave = db.session.get(LeaveRequest, leave_id)
    assert leave in alice.leave_requests
    assert leave.employee.id == alice.id


def test_password_is_hashed_never_plaintext(db, users):
    alice = db.session.get(Employee, users["alice"])
    assert alice.password_hash != TEST_PASSWORD
    assert alice.check_password(TEST_PASSWORD)
    assert not alice.check_password("wrong")
    assert "password_hash" not in alice.to_dict()


def test_email_must_be_unique(db, users):
    duplicate = Employee(full_name="Dup", email="alice@test.local", role="Employee", password_hash="x")
    db.session.add(duplicate)
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_database_rejects_invalid_role_status_and_dates(db, users):
    db.session.add(Employee(full_name="X", email="x@test.local", role="SuperUser", password_hash="x"))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()

    db.session.add(LeaveRequest(employee_id=users["alice"], leave_type="Casual", reason="abc",
                                start_date=date(2026, 12, 20), end_date=date(2026, 12, 18)))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_foreign_key_is_enforced(db, users):
    db.session.add(LeaveRequest(employee_id=9999, leave_type="Casual", reason="abc",
                                start_date=date(2026, 12, 1), end_date=date(2026, 12, 2)))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()
