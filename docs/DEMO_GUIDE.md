# Demonstration guide

Record one short video (or take screenshots) following these steps. Each step maps to the
evaluation checklist in section 19 of the assignment.

## Setup (once)
```bash
cd api_app
flask --app run db upgrade
flask --app run create-admin --email admin@example.com
flask --app run seed-demo
```

## 1. API and database start – the two related tables
* Terminal 1: `cd api_app && python run.py` – show the `app.startup` log line.
* Show the tables: `python -c "import sqlite3;c=sqlite3.connect('instance/leave_management.db');print(c.execute(\"select sql from sqlite_master where type='table'\").fetchall())"`
  (or open the DB in DB Browser for SQLite) – point out the FOREIGN KEY and CHECK constraints.

## 2. Separate client – log in as an Employee
* Terminal 2: `cd client_app && python run.py`; open http://127.0.0.1:5001.
* Log in as `asha@example.com`. Open DevTools → Network: the login is an XHR to `/ajax/login`, and its response contains **no token**. In Application → Cookies, `elms_session` is HttpOnly and is just a random id.

## 3. Create a request – appears via AJAX
* Fill the form and submit: the button shows “Submitting…”, then the list and summary refresh in place (no page reload; the new row is highlighted). Try an end date before the start date and an empty reason to show validation messages.

## 4. Access another employee's request – denied
* In DevTools console (logged in as Asha), run:
  ```js
  App.api("GET", "/ajax/leaves/4").fail(x => console.log(x.status, x.responseJSON))   // 404
  App.api("PATCH", "/ajax/leaves/4/decision", {status: "Approved"}).fail(x => console.log(x.status, x.responseJSON))   // 403
  ```
  (use an id belonging to Rahul). Also show the curl example from README §7 to prove the API itself enforces it.

## 5. Admin – view all, approve/reject, updated status
* Log out, log in as the admin. Filter by status/employee/date. Click **Decide**, add a comment, Approve or Reject: the row updates and the summary changes. Open **History** for an employee. Try deciding the same request again via console → 409.

## 6. Logout and protected pages
* Click **Log out**, then visit http://127.0.0.1:5001/dashboard and /admin → redirected to login. In the console, `$.get("/ajax/leaves")` → 401.

## 7. Cache behaviour before/after a mutation
* `cd api_app && python scripts/demo_cache.py asha@example.com` → MISS, HIT, create, MISS with the new count.
* In the UI the list header shows “Served from cache” / “Fresh from database”.

## 8. Logs
* `tail -n 30 api_app/logs/leave_api.log` (Windows: `Get-Content api_app\logs\leave_api.log -Tail 30`) – show `auth.login_success`, `auth.login_failed`, `leave.created`, `leave.approved`, `authz.denied` / `authz.ownership_denied`, `cache.hit` / `cache.miss` / `cache.invalidated`.
* Show that no password, token or cookie value appears: `grep -c eyJ api_app/logs/*.log` → 0.

## 9. Tests
* From the project root: `pytest -v` → 74 passed. Save the output (`pytest -v > docs/test_results.txt`).
