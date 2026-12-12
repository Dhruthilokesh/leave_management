"""Demonstrate caching against a RUNNING API (python run.py must be running).

Usage:
    python scripts/demo_cache.py <employee-email>
The password is read from a hidden prompt (or DEMO_PASSWORD env var).
Shows: MISS -> HIT -> create (invalidates) -> MISS with fresh data.
"""
import getpass
import os
import sys
from datetime import date, timedelta

import requests

API = os.environ.get("API_BASE_URL", "http://127.0.0.1:5000")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    email = sys.argv[1]
    password = os.environ.get("DEMO_PASSWORD") or getpass.getpass(f"Password for {email}: ")
    login = requests.post(f"{API}/api/auth/login", json={"email": email, "password": password}, timeout=5)
    if login.status_code != 200:
        sys.exit(f"Login failed: {login.status_code} {login.json().get('error')}")
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    def read(label):
        r = requests.get(f"{API}/api/leaves", headers=headers, timeout=5)
        print(f"{label:<34} X-Cache={r.headers.get('X-Cache'):<5} count={r.json()['count']}")

    read("1. First read")
    read("2. Second read (same user)")
    start = date.today() + timedelta(days=200 + date.today().toordinal() % 100)
    created = requests.post(f"{API}/api/leaves", headers=headers, timeout=5, json={
        "leave_type": "Casual", "start_date": start.isoformat(),
        "end_date": start.isoformat(), "reason": "Cache demo request"})
    print(f"{'3. Create leave request':<34} HTTP {created.status_code} id={created.json().get('leave', {}).get('id')}")
    read("4. Read after mutation")


if __name__ == "__main__":
    main()
