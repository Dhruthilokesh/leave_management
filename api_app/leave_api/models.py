"""Database models: Employee (1) ----< (many) LeaveRequest."""
from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db

ROLE_ADMIN = "Admin"
ROLE_EMPLOYEE = "Employee"
ROLES = (ROLE_ADMIN, ROLE_EMPLOYEE)

STATUS_PENDING = "Pending"
STATUS_APPROVED = "Approved"
STATUS_REJECTED = "Rejected"
STATUSES = (STATUS_PENDING, STATUS_APPROVED, STATUS_REJECTED)
DECISION_STATUSES = (STATUS_APPROVED, STATUS_REJECTED)

LEAVE_TYPES = ("Casual", "Sick", "Earned", "Unpaid")


def utcnow():
    return datetime.now(timezone.utc)


def _in_list(column, values):
    quoted = ", ".join(f"'{v}'" for v in values)  # constants only, never user input
    return f"{column} IN ({quoted})"


def _iso(value):
    return value.isoformat() if value else None


class Employee(db.Model):
    __tablename__ = "employees"
    __table_args__ = (db.CheckConstraint(_in_list("role", ROLES), name="ck_employees_role"),)

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default=ROLE_EMPLOYEE)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    # One employee -> many leave requests (bidirectional with LeaveRequest.employee).
    leave_requests = db.relationship(
        "LeaveRequest",
        back_populates="employee",
        cascade="all, delete-orphan",
        order_by="LeaveRequest.created_at.desc()",
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self):
        return self.role == ROLE_ADMIN

    def to_dict(self):
        # Never includes password_hash.
        return {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "role": self.role,
            "is_active": self.is_active,
            "created_at": _iso(self.created_at),
        }

    def __repr__(self):
        return f"<Employee id={self.id} role={self.role}>"


class LeaveRequest(db.Model):
    __tablename__ = "leave_requests"
    __table_args__ = (
        db.CheckConstraint(_in_list("status", STATUSES), name="ck_leave_status"),
        db.CheckConstraint(_in_list("leave_type", LEAVE_TYPES), name="ck_leave_type"),
        db.CheckConstraint("end_date >= start_date", name="ck_leave_date_range"),
    )

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(
        db.Integer,
        db.ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    leave_type = db.Column(db.String(20), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String(500), nullable=False)
    status = db.Column(db.String(20), nullable=False, default=STATUS_PENDING, index=True)
    admin_comment = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=True, onupdate=utcnow)
    decided_at = db.Column(db.DateTime(timezone=True), nullable=True)

    employee = db.relationship("Employee", back_populates="leave_requests")

    @property
    def days(self):
        return (self.end_date - self.start_date).days + 1

    @property
    def is_pending(self):
        return self.status == STATUS_PENDING

    def to_dict(self):
        return {
            "id": self.id,
            "employee_id": self.employee_id,
            "employee_name": self.employee.full_name if self.employee else None,
            "leave_type": self.leave_type,
            "start_date": _iso(self.start_date),
            "end_date": _iso(self.end_date),
            "days": self.days,
            "reason": self.reason,
            "status": self.status,
            "admin_comment": self.admin_comment,
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
            "decided_at": _iso(self.decided_at),
        }

    def __repr__(self):
        return f"<LeaveRequest id={self.id} employee_id={self.employee_id} status={self.status}>"
