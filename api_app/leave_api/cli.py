"""Flask CLI commands: database init, admin creation and demo seed data."""
import os
from datetime import date, timedelta

import click

from .extensions import db
from .models import ROLE_ADMIN, ROLE_EMPLOYEE, STATUS_APPROVED, STATUS_REJECTED, Employee, LeaveRequest
from .utils.validators import EMAIL_RE

MIN_PASSWORD = 8


def _validate_password(password):
    if len(password) < MIN_PASSWORD:
        raise click.BadParameter(f"Password must be at least {MIN_PASSWORD} characters.")
    return password


def _create_user(email, name, password, role):
    email = email.strip().lower()
    if not EMAIL_RE.match(email):
        raise click.BadParameter(f"Invalid email: {email}")
    if Employee.query.filter_by(email=email).first():
        click.echo(f"Skipped: {email} already exists.")
        return None
    user = Employee(full_name=name.strip(), email=email, role=role, is_active=True)
    user.set_password(_validate_password(password))
    db.session.add(user)
    db.session.commit()
    click.echo(f"Created {role}: {email} (id={user.id})")
    return user


def register_cli(app):
    @app.cli.command("init-db")
    def init_db():
        """Create all tables (alternative to `flask db upgrade`)."""
        db.create_all()
        click.echo("Tables created: " + ", ".join(sorted(db.metadata.tables)))

    @app.cli.command("create-admin")
    @click.option("--email", default=lambda: os.environ.get("ADMIN_EMAIL"), help="Admin email")
    @click.option("--name", default=lambda: os.environ.get("ADMIN_NAME", "System Administrator"))
    def create_admin(email, name):
        """Create the Admin account. Password comes from ADMIN_PASSWORD or a hidden prompt."""
        if not email:
            email = click.prompt("Admin email")
        password = os.environ.get("ADMIN_PASSWORD") or click.prompt(
            "Admin password", hide_input=True, confirmation_prompt=True)
        _create_user(email, name, password, ROLE_ADMIN)

    @app.cli.command("seed-demo")
    @click.option("--password", default=lambda: os.environ.get("DEMO_PASSWORD"),
                  help="Password for the demo employees (or DEMO_PASSWORD env var).")
    def seed_demo(password):
        """Create two demo employees with a few leave requests."""
        if not password:
            password = click.prompt("Password for demo employees", hide_input=True, confirmation_prompt=True)
        today = date.today()
        people = [("Asha Verma", "asha@example.com"), ("Rahul Mehta", "rahul@example.com")]
        for name, email in people:
            user = _create_user(email, name, password, ROLE_EMPLOYEE)
            if user is None:
                continue
            offset = 7 if email.startswith("asha") else 20
            db.session.add_all([
                LeaveRequest(employee=user, leave_type="Casual", reason="Family function",
                             start_date=today + timedelta(days=offset),
                             end_date=today + timedelta(days=offset + 1)),
                LeaveRequest(employee=user, leave_type="Sick", reason="Fever and doctor visit",
                             start_date=today - timedelta(days=offset),
                             end_date=today - timedelta(days=offset - 1),
                             status=STATUS_APPROVED, admin_comment="Get well soon."),
                LeaveRequest(employee=user, leave_type="Earned", reason="Long trip abroad",
                             start_date=today + timedelta(days=offset + 30),
                             end_date=today + timedelta(days=offset + 40),
                             status=STATUS_REJECTED, admin_comment="Quarter-end freeze."),
            ])
            db.session.commit()
            click.echo(f"  added 3 leave requests for {email}")
