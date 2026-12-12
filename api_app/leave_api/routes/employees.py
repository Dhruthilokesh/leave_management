"""Admin-only employee directory and per-employee request history."""
from flask import Blueprint, jsonify

from ..errors import ApiError
from ..extensions import db
from ..models import ROLE_ADMIN, ROLE_EMPLOYEE, Employee, LeaveRequest
from ..utils.security import roles_required

bp = Blueprint("employees", __name__, url_prefix="/api/employees")


@bp.get("")
@roles_required(ROLE_ADMIN)
def list_employees():
    counts = dict(
        db.session.query(LeaveRequest.employee_id, db.func.count(LeaveRequest.id))
        .group_by(LeaveRequest.employee_id).all()
    )
    employees = Employee.query.filter_by(role=ROLE_EMPLOYEE).order_by(Employee.full_name).all()
    items = [{**e.to_dict(), "request_count": counts.get(e.id, 0)} for e in employees]
    return jsonify({"items": items, "count": len(items)})


@bp.get("/<int:employee_id>/leaves")
@roles_required(ROLE_ADMIN)
def employee_history(employee_id):
    employee = db.session.get(Employee, employee_id)
    if employee is None:
        raise ApiError(404, "Employee not found.", "not_found")
    items = [leave.to_dict() for leave in employee.leave_requests]  # ORM relationship
    return jsonify({"employee": employee.to_dict(), "items": items, "count": len(items)})
