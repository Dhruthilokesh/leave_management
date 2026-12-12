"""Server-side validation and normalisation of all client input."""
import re
from datetime import date

from flask import request

from ..errors import ValidationError
from ..models import DECISION_STATUSES, LEAVE_TYPES, STATUSES

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
LEAVE_FIELDS = ("leave_type", "start_date", "end_date", "reason")
PROTECTED_FIELDS = {"status", "admin_comment", "employee_id", "id", "created_at",
                    "updated_at", "decided_at"}
REASON_MIN, REASON_MAX = 3, 500
COMMENT_MAX = 500


def get_json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValidationError({"body": "Request body must be a JSON object."}, "Invalid JSON body.")
    return data


def _canonical(value, choices):
    if not isinstance(value, str):
        return None
    lookup = {c.lower(): c for c in choices}
    return lookup.get(value.strip().lower())


def parse_date(value, field, errors):
    if value in (None, ""):
        errors[field] = "This field is required."
        return None
    if not isinstance(value, str):
        errors[field] = "Use the date format YYYY-MM-DD."
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        errors[field] = "Use a valid date in the format YYYY-MM-DD."
        return None


def validate_login(data):
    errors = {}
    email = data.get("email")
    password = data.get("password")
    if not isinstance(email, str) or not email.strip():
        errors["email"] = "Email is required."
    elif len(email) > 255 or not EMAIL_RE.match(email.strip()):
        errors["email"] = "Enter a valid email address."
    if not isinstance(password, str) or not password:
        errors["password"] = "Password is required."
    elif len(password) > 128:
        errors["password"] = "Password is too long."
    if errors:
        raise ValidationError(errors)
    return email.strip().lower(), password


def validate_leave_payload(data, partial=False):
    """Validate create (partial=False) or update (partial=True) payloads.

    Employees may only send leave_type, start_date, end_date and reason.
    status / admin_comment / employee_id are rejected outright.
    """
    errors = {}
    for key in data:
        if key in PROTECTED_FIELDS:
            errors[key] = "This field cannot be set through this endpoint."
        elif key not in LEAVE_FIELDS:
            errors[key] = "Unknown field."

    cleaned = {}
    if not partial or "leave_type" in data:
        leave_type = _canonical(data.get("leave_type"), LEAVE_TYPES)
        if data.get("leave_type") in (None, ""):
            errors["leave_type"] = "This field is required."
        elif leave_type is None:
            errors["leave_type"] = f"Choose one of: {', '.join(LEAVE_TYPES)}."
        else:
            cleaned["leave_type"] = leave_type

    for field in ("start_date", "end_date"):
        if not partial or field in data:
            value = parse_date(data.get(field), field, errors)
            if value:
                cleaned[field] = value

    if not partial or "reason" in data:
        reason = data.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            errors["reason"] = "This field is required."
        else:
            reason = " ".join(reason.split())  # normalise whitespace
            if len(reason) < REASON_MIN:
                errors["reason"] = f"Reason must be at least {REASON_MIN} characters."
            elif len(reason) > REASON_MAX:
                errors["reason"] = f"Reason must be at most {REASON_MAX} characters."
            else:
                cleaned["reason"] = reason

    start, end = cleaned.get("start_date"), cleaned.get("end_date")
    if start and end and end < start:
        errors["end_date"] = "End date cannot be before the start date."

    if partial and not cleaned and not errors:
        errors["body"] = "Provide at least one field to update."
    if errors:
        raise ValidationError(errors)
    return cleaned


def validate_decision_payload(data):
    errors = {}
    for key in data:
        if key not in ("status", "admin_comment"):
            errors[key] = "Unknown field."
    status = _canonical(data.get("status"), DECISION_STATUSES)
    if data.get("status") in (None, ""):
        errors["status"] = "This field is required."
    elif status is None:
        errors["status"] = "Status must be Approved or Rejected."

    comment = data.get("admin_comment")
    if comment is not None and not isinstance(comment, str):
        errors["admin_comment"] = "Comment must be text."
    elif isinstance(comment, str):
        comment = comment.strip() or None
        if comment and len(comment) > COMMENT_MAX:
            errors["admin_comment"] = f"Comment must be at most {COMMENT_MAX} characters."
    if errors:
        raise ValidationError(errors)
    return status, comment


def validate_filters(args, is_admin):
    errors, filters = {}, {}
    status = args.get("status")
    if status:
        canonical = _canonical(status, STATUSES)
        if canonical is None:
            errors["status"] = "Status must be Pending, Approved or Rejected."
        filters["status"] = canonical
    if is_admin:
        employee_id = args.get("employee_id")
        if employee_id:
            if not employee_id.isdigit():
                errors["employee_id"] = "Employee id must be a number."
            else:
                filters["employee_id"] = int(employee_id)
        for key in ("from_date", "to_date"):
            if args.get(key):
                value = parse_date(args.get(key), key, errors)
                if value:
                    filters[key] = value
        if filters.get("from_date") and filters.get("to_date") and filters["to_date"] < filters["from_date"]:
            errors["to_date"] = "'To' date cannot be before 'From' date."
    if errors:
        raise ValidationError(errors, "Invalid filter values.")
    return filters
