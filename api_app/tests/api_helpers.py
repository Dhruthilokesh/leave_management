"""Plain helper functions/constants shared by the API tests."""
from datetime import date, timedelta

TEST_PASSWORD = "Test-Password#123"
BASE_DATE = date.today() + timedelta(days=30)


def login(client, email, password=TEST_PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def valid_payload(offset=0, length=2, **overrides):
    payload = {
        "leave_type": "Casual",
        "start_date": (BASE_DATE + timedelta(days=offset)).isoformat(),
        "end_date": (BASE_DATE + timedelta(days=offset + length - 1)).isoformat(),
        "reason": "Family function",
    }
    payload.update(overrides)
    return payload
