"""Business rules for leave requests. Routes stay thin; rules live here."""
import logging

from ..errors import ApiError, ValidationError
from ..extensions import db
from ..models import (STATUS_APPROVED, STATUS_PENDING, Employee,
                      LeaveRequest, utcnow)
from . import cache_service

log = logging.getLogger("leave_api.leaves")


def _not_found():
    return ApiError(404, "Leave request not found.", "not_found")


def _scoped_query(user, filters):
    query = LeaveRequest.query.join(Employee)
    if not user.is_admin:
        query = query.filter(LeaveRequest.employee_id == user.id)
    elif filters.get("employee_id"):
        query = query.filter(LeaveRequest.employee_id == filters["employee_id"])
    if filters.get("status"):
        query = query.filter(LeaveRequest.status == filters["status"])
    # Date-range filter: requests that overlap the window.
    if filters.get("from_date"):
        query = query.filter(LeaveRequest.end_date >= filters["from_date"])
    if filters.get("to_date"):
        query = query.filter(LeaveRequest.start_date <= filters["to_date"])
    return query


def list_leaves(user, filters):
    def load():
        rows = _scoped_query(user, filters).order_by(
            LeaveRequest.created_at.desc(), LeaveRequest.id.desc()).all()
        return [row.to_dict() for row in rows]

    return cache_service.get_or_load("list", user, filters, load)


def summary(user):
    def load():
        counts = {"Pending": 0, "Approved": 0, "Rejected": 0}
        query = db.session.query(LeaveRequest.status, db.func.count(LeaveRequest.id))
        if not user.is_admin:
            query = query.filter(LeaveRequest.employee_id == user.id)
        for status, count in query.group_by(LeaveRequest.status).all():
            counts[status] = count
        approved_days = 0
        days_query = LeaveRequest.query.filter(LeaveRequest.status == STATUS_APPROVED)
        if not user.is_admin:
            days_query = days_query.filter(LeaveRequest.employee_id == user.id)
        for leave in days_query.all():
            approved_days += leave.days
        return {"counts": counts, "total": sum(counts.values()), "approved_days": approved_days}

    return cache_service.get_or_load("summary", user, {}, load)


def get_for_user(user, leave_id):
    """Admins may read any request; employees only their own (404 otherwise)."""
    leave = db.session.get(LeaveRequest, leave_id)
    if leave is None:
        raise _not_found()
    if not user.is_admin and leave.employee_id != user.id:
        log.warning("Ownership violation", extra={
            "event": "authz.ownership_denied", "actor_id": user.id, "leave_id": leave_id})
        raise _not_found()  # do not reveal that someone else's record exists
    return leave


def _check_overlap(employee_id, start, end, exclude_id=None):
    query = LeaveRequest.query.filter(
        LeaveRequest.employee_id == employee_id,
        LeaveRequest.status.in_((STATUS_PENDING, STATUS_APPROVED)),
        LeaveRequest.start_date <= end,
        LeaveRequest.end_date >= start,
    )
    if exclude_id is not None:
        query = query.filter(LeaveRequest.id != exclude_id)
    clash = query.first()
    if clash:
        raise ApiError(409, f"These dates overlap your existing request #{clash.id} "
                            f"({clash.start_date} to {clash.end_date}).", "overlap",
                       {"start_date": "Dates overlap an existing request."})


def create(user, data):
    _check_overlap(user.id, data["start_date"], data["end_date"])
    leave = LeaveRequest(employee_id=user.id, status=STATUS_PENDING, **data)
    db.session.add(leave)
    db.session.commit()
    log.info("Leave request created", extra={"event": "leave.created", "leave_id": leave.id, "actor_id": user.id})
    cache_service.invalidate_leaves("create", leave.id)
    return leave


def _owned_pending(user, leave_id, action):
    leave = get_for_user(user, leave_id)
    if not leave.is_pending:
        log.warning("Change to decided request refused", extra={
            "event": "leave.state_denied", "action": action, "leave_id": leave.id,
            "actor_id": user.id, "status": leave.status})
        raise ApiError(409, f"Only Pending requests can be {action}. This request is {leave.status}.",
                       "invalid_state")
    return leave


def update(user, leave_id, data):
    leave = _owned_pending(user, leave_id, "edited")
    start = data.get("start_date", leave.start_date)
    end = data.get("end_date", leave.end_date)
    if end < start:
        raise ValidationError({"end_date": "End date cannot be before the start date."})
    _check_overlap(user.id, start, end, exclude_id=leave.id)
    for field, value in data.items():
        setattr(leave, field, value)
    db.session.commit()
    log.info("Leave request updated", extra={
        "event": "leave.updated", "leave_id": leave.id, "actor_id": user.id, "fields": sorted(data)})
    cache_service.invalidate_leaves("update", leave.id)
    return leave


def cancel(user, leave_id):
    leave = _owned_pending(user, leave_id, "cancelled")
    db.session.delete(leave)
    db.session.commit()
    log.info("Leave request cancelled", extra={"event": "leave.cancelled", "leave_id": leave_id, "actor_id": user.id})
    cache_service.invalidate_leaves("cancel", leave_id)


def decide(admin, leave_id, status, comment):
    """Business rule: a decision is final. Approved/Rejected requests cannot be re-decided."""
    leave = db.session.get(LeaveRequest, leave_id)
    if leave is None:
        raise _not_found()
    if not leave.is_pending:
        log.warning("Re-decision refused", extra={
            "event": "leave.state_denied", "action": "decide", "leave_id": leave.id,
            "actor_id": admin.id, "status": leave.status})
        raise ApiError(409, f"This request is already {leave.status} and cannot be changed.", "invalid_state")
    leave.status = status
    leave.admin_comment = comment
    leave.decided_at = utcnow()
    db.session.commit()
    event = "leave.approved" if status == STATUS_APPROVED else "leave.rejected"
    log.info(f"Leave request {status.lower()}", extra={"event": event, "leave_id": leave.id, "actor_id": admin.id})
    cache_service.invalidate_leaves("decision", leave.id)
    return leave
