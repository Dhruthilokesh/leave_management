"""Leave request endpoints. Authorization is enforced here, never only in the UI."""
from flask import Blueprint, jsonify, request, url_for
from flask_jwt_extended import current_user, jwt_required

from ..models import ROLE_ADMIN, ROLE_EMPLOYEE
from ..services import leave_service
from ..utils.security import roles_required
from ..utils.validators import (get_json_body, validate_decision_payload,
                                validate_filters, validate_leave_payload)

bp = Blueprint("leaves", __name__, url_prefix="/api/leaves")


def _with_cache_header(response, hit):
    response.headers["X-Cache"] = "HIT" if hit else "MISS"
    return response


@bp.get("")
@jwt_required()
def list_leaves():
    """Admin: all requests (filterable). Employee: only their own."""
    filters = validate_filters(request.args, current_user.is_admin)
    items, hit = leave_service.list_leaves(current_user, filters)
    return _with_cache_header(jsonify({"items": items, "count": len(items)}), hit)


@bp.get("/summary")
@jwt_required()
def leave_summary():
    data, hit = leave_service.summary(current_user)
    return _with_cache_header(jsonify(data), hit)


@bp.post("")
@roles_required(ROLE_EMPLOYEE)
def create_leave():
    data = validate_leave_payload(get_json_body(), partial=False)
    leave = leave_service.create(current_user, data)
    response = jsonify({"message": "Leave request submitted.", "leave": leave.to_dict()})
    response.status_code = 201
    response.headers["Location"] = url_for("leaves.get_leave", leave_id=leave.id)
    return response


@bp.get("/<int:leave_id>")
@jwt_required()
def get_leave(leave_id):
    leave = leave_service.get_for_user(current_user, leave_id)
    return jsonify({"leave": leave.to_dict()})


@bp.route("/<int:leave_id>", methods=["PUT", "PATCH"])
@roles_required(ROLE_EMPLOYEE)
def update_leave(leave_id):
    partial = request.method == "PATCH"
    data = validate_leave_payload(get_json_body(), partial=partial)
    leave = leave_service.update(current_user, leave_id, data)
    return jsonify({"message": "Leave request updated.", "leave": leave.to_dict()})


@bp.delete("/<int:leave_id>")
@roles_required(ROLE_EMPLOYEE)
def cancel_leave(leave_id):
    leave_service.cancel(current_user, leave_id)
    return jsonify({"message": "Leave request cancelled.", "id": leave_id})


@bp.patch("/<int:leave_id>/decision")
@roles_required(ROLE_ADMIN)
def decide_leave(leave_id):
    status, comment = validate_decision_payload(get_json_body())
    leave = leave_service.decide(current_user, leave_id, status, comment)
    return jsonify({"message": f"Leave request {status.lower()}.", "leave": leave.to_dict()})
