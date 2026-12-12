# Employee Leave Management System

Two independently runnable Flask applications:

| App | Folder | Port | Role |
|---|---|---|---|
| REST API | `api_app/` | 5000 | Authentication (JWT), authorization, business rules, SQLAlchemy, caching |
| Client UI | `client_app/` | 5001 | Jinja + Bootstrap + jQuery AJAX, server-side session, CSRF |

```
Browser ──jQuery AJAX──▶ Client Flask app (/ajax/* routes, server-side session holds the JWT)
                              │  HTTP + "Authorization: Bearer <token>"
                              ▼
                         Flask REST API (/api/*)  ──SQLAlchemy──▶ SQLite (MySQL optional)
```

The browser only ever talks to the Client app. The JWT is stored in the Client's
**server-side** session (Flask-Session, file-backed); the browser cookie holds an
opaque random session id, so the token is never visible to JavaScript, URLs or
localStorage.

---

## 1. Prerequisites

* Python 3.10 or newer (tested on 3.12)
* pip, Git
* No Node or internet needed at runtime: jQuery 3.7.1 and Bootstrap 5.3.3 are bundled in `client_app/leave_client/static/vendor/`.

## 2. Installation

From the project root:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt          # installs both apps + pytest
```

(Each app also has its own `requirements.txt` if you prefer separate environments.)

## 3. Environment variables

Copy the examples and put real secrets in the copies (the `.env` files are git-ignored):

```bash
cp api_app/.env.example api_app/.env          # Windows: copy api_app\.env.example api_app\.env
cp client_app/.env.example client_app/.env
python -c "import secrets; print(secrets.token_hex(32))"   # run 3 times: SECRET_KEY, JWT_SECRET_KEY, CLIENT_SECRET_KEY
```

| Variable | App | Purpose | Default |
|---|---|---|---|
| `SECRET_KEY` | API | Flask secret | random per process in development; **required** when `APP_ENV=production` |
| `JWT_SECRET_KEY` | API | Signs access tokens | same as above |
| `JWT_EXPIRES_MINUTES` | API | Access-token lifetime | 30 |
| `DATABASE_URL` | API | SQLAlchemy URL | SQLite at `api_app/instance/leave_management.db` |
| `LEAVE_CACHE_TTL` | API | Cache TTL in seconds | 60 |
| `LOG_LEVEL`, `LOG_DIR`, `LOG_MAX_BYTES`, `LOG_BACKUP_COUNT` | both | Logging | INFO, `logs`, 1 MB, 5 files |
| `ADMIN_EMAIL`, `ADMIN_NAME`, `ADMIN_PASSWORD` | API | Optional input for `flask create-admin` | prompts if unset |
| `DEMO_PASSWORD` | API | Optional input for `flask seed-demo` | prompts if unset |
| `CLIENT_SECRET_KEY` | Client | Signs the session id cookie and CSRF tokens | random per process in development |
| `API_BASE_URL` | Client | Where the API runs | `http://127.0.0.1:5000` |
| `SESSION_MINUTES` | Client | Session lifetime | 30 |
| `SESSION_COOKIE_SECURE` | Client | Send cookie only over HTTPS | false (true in production) |

> If a secret is missing in development the app generates a random one and logs a warning (sessions/tokens then reset on restart). Production refuses to start without them.

## 4. Database setup

```bash
cd api_app
flask --app run db upgrade        # applies migrations/ -> creates employees + leave_requests
# (alternative without Alembic: flask --app run init-db)
```

Schema: `employees` (id PK, full_name, email UNIQUE, password_hash, role CHECK Admin/Employee, is_active, created_at)
and `leave_requests` (id PK, employee_id FK→employees.id, leave_type, start_date, end_date, reason,
status CHECK Pending/Approved/Rejected, admin_comment, created_at, updated_at, decided_at, CHECK end_date ≥ start_date).
SQLAlchemy relationship is bidirectional: `Employee.leave_requests` ⇄ `LeaveRequest.employee`.
SQLite foreign-key enforcement is switched on for every connection.

## 5. Admin account creation (no committed credentials)

```bash
flask --app run create-admin --email admin@example.com     # password asked twice (hidden)
flask --app run seed-demo                                   # optional: 2 demo employees + sample requests
```
Both commands can read `ADMIN_PASSWORD` / `DEMO_PASSWORD` from your local `.env` instead of prompting.
Demo employees: `asha@example.com`, `rahul@example.com` (password = the one you chose).
Passwords are hashed with Werkzeug (scrypt); plaintext is never stored.

## 6. Run

Two terminals, both with the virtual environment active:

```bash
# Terminal 1 - API on http://127.0.0.1:5000
cd api_app && python run.py

# Terminal 2 - Client on http://127.0.0.1:5001
cd client_app && python run.py
```
Open **http://127.0.0.1:5001**. HTTP is for local development only; deploy behind HTTPS
(and set `SESSION_COOKIE_SECURE=true`).

## 7. REST API endpoints

All bodies are JSON. Errors look like `{"error": "...", "code": "...", "details": {"field": "message"}}`.

| Method & path | Access | Purpose | Success | Typical errors |
|---|---|---|---|---|
| `POST /api/auth/login` | Public | Verify credentials, issue JWT + `{id, full_name, role}` | 200 | 400, 401 |
| `GET /api/auth/me` | Authenticated | Current user | 200 | 401 |
| `POST /api/auth/logout` | Authenticated | Revoke the current token (jti blocklist) | 200 | 401 |
| `GET /api/leaves` | Admin / Employee | List; employees get only their own. Filters: `status`; admin also `employee_id`, `from_date`, `to_date`. **Cached** | 200 | 400, 401 |
| `GET /api/leaves/summary` | Admin / Employee | Counts by status (scoped). **Cached** | 200 | 401 |
| `POST /api/leaves` | Employee | Create for the current employee | 201 | 400, 401, 403, 409 |
| `GET /api/leaves/{id}` | Admin / Owner | One request | 200 | 401, 404 |
| `PUT /api/leaves/{id}` | Owner | Replace editable fields (all four required) on a Pending request | 200 | 400, 403, 404, 409 |
| `PATCH /api/leaves/{id}` | Owner | Partial update on a Pending request | 200 | 400, 403, 404, 409 |
| `DELETE /api/leaves/{id}` | Owner | Cancel (delete) a Pending request | 200 | 403, 404, 409 |
| `PATCH /api/leaves/{id}/decision` | Admin | `{"status": "Approved"|"Rejected", "admin_comment": "optional"}` | 200 | 400, 403, 404, 409 |
| `GET /api/employees` | Admin | Employees with request counts | 200 | 401, 403 |
| `GET /api/employees/{id}/leaves` | Admin | One employee's request history | 200 | 403, 404 |
| `GET /api/health` | Public | Liveness | 200 | – |

### Business rules (enforced in the API)
* Employees read, edit and cancel **only their own** requests. Someone else's request returns **404** (existence is not revealed) and is logged as `authz.ownership_denied`.
* Employees can never approve/reject (**403**, logged as `authz.denied`) and cannot send `status`, `admin_comment` or `employee_id` in create/update (**400**).
* Admins see everything and decide only **Pending** requests. **Documented rule: decisions are final** – changing an Approved/Rejected request returns **409**. Admins do not create/edit/cancel employees' requests (403).
* Edit/cancel is allowed only while Pending (**409** otherwise).
* `start_date ≤ end_date` (single-day leave allowed). Dates must be `YYYY-MM-DD`. Leave types: Casual, Sick, Earned, Unpaid (case-insensitive input, stored canonical). Reason 3–500 chars, whitespace normalised.
* A new/edited request may not overlap the same employee's Pending/Approved requests (**409**).
* Inactive accounts cannot log in; tokens of deactivated users stop working immediately.

### Quick API check with curl
```bash
TOKEN=$(curl -s -X POST localhost:5000/api/auth/login -H "Content-Type: application/json" \
  -d '{"email":"asha@example.com","password":"<your password>"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
curl -i localhost:5000/api/leaves -H "Authorization: Bearer $TOKEN"
curl -i -X PATCH localhost:5000/api/leaves/1/decision -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"status":"Approved"}'     # -> 403 for an employee
```

## 8. Client application

* Pages: `/login`, `/dashboard` (employee), `/admin` (admin). Each page is a shell; all data is loaded and changed through **jQuery AJAX** calls to the client's `/ajax/*` routes, which call the API server-side with the session's token.
* AJAX covers login, logout, loading lists/summaries, creating, editing, cancelling and admin decisions, filters and employee history. Sections update in place (no full reloads); changed rows are briefly highlighted.
* Loading indicators, disabled buttons while a request is in flight (no duplicate submissions), toast/inline success and error messages, field-level validation messages from the API.
* Untrusted data is inserted only with jQuery `.text()` / DOM building – never as HTML. A strict Content-Security-Policy (`script-src 'self'`, no inline scripts) adds a second layer.
* Navigation and buttons are role-appropriate, but the API remains the security boundary.
* Expired/invalid token: the API returns 401 → the client clears the session and replies `401 {"redirect": "/login?expired=1"}` → the shared jQuery error handler sends the user to the login page with a message.

## 9. Sessions and security

* Flask-Session (cachelib `FileSystemCache` in `client_app/instance/flask_session`, files mode 600). Cookie `elms_session`: **HttpOnly**, **SameSite=Lax**, **Secure** when `SESSION_COOKIE_SECURE=true`. Session id is regenerated on login (prevents fixation) and cleared on logout; logout also revokes the JWT at the API.
* **CSRF**: Flask-WTF `CSRFProtect` on all POST/PUT/PATCH/DELETE. The token is in a `<meta>` tag and sent by `$.ajaxSetup` as `X-CSRFToken`.
* Passwords hashed with Werkzeug; ORM-only queries (parameterised); all input validated and normalised server-side; safe, generic error messages (no stack traces, hashes, tokens or secrets in responses); identical message for unknown email vs wrong password.
* **CORS is not enabled**: the browser never calls the API cross-origin (the client calls it server-to-server), so no CORS headers are needed.
* Security headers: `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, CSP, `Cache-Control: no-store` on dynamic responses.

## 10. Caching (Flask-Caching)

* Cached reads: `GET /api/leaves` (with its filters) and `GET /api/leaves/summary`.
* **TTL**: `LEAVE_CACHE_TTL` seconds (default 60).
* **Key scoping**: `leaves:v<version>:<kind>:admin:<hash>` or `leaves:v<version>:<kind>:employee:<id>:<hash>` – an employee's id is part of every key, so private data can never be served to another user.
* **Invalidation**: create, update, cancel, approve and reject bump a version stamp, so the next read is a MISS with fresh data (old entries expire on their own).
* Every cached endpoint returns `X-Cache: HIT|MISS`; the UI shows “Served from cache” / “Fresh from database”; logs record `cache.hit`, `cache.miss`, `cache.invalidated`.
* Login responses, tokens and auth data are never cached (`Cache-Control: no-store`).
* Production: `SimpleCache` is per-process; use Redis (`CACHE_TYPE=RedisCache`, `CACHE_REDIS_URL=...`) so all workers share the cache and the token blocklist.

**Demonstration** (API running, demo data seeded):
```bash
cd api_app && python scripts/demo_cache.py asha@example.com
1. First read                      X-Cache=MISS  count=3
2. Second read (same user)         X-Cache=HIT   count=3
3. Create leave request            HTTP 201 id=7
4. Read after mutation             X-Cache=MISS  count=4
```

## 11. Logging

* JSON lines to the console and to rotating files `logs/leave_api.log` and `logs/leave_client.log` (1 MB × 5 backups → bounded retention; tune with `LOG_MAX_BYTES`/`LOG_BACKUP_COUNT`). Log files are git-ignored.
* Events: `app.startup` (env, DB type, cache settings – no secrets), `auth.login_success` / `auth.login_failed` (user id or masked email), `auth.logout`, `auth.token_expired`, `authz.denied`, `authz.ownership_denied`, `leave.created|updated|cancelled|approved|rejected` (leave_id + actor_id), `leave.state_denied`, `cache.*`, `http.request`, `error.unhandled` (with stack trace, server-side only), `security.csrf_failed`.
* Levels: INFO for normal activity, WARNING for denied/failed actions, ERROR for unexpected failures.
* A `request_id` is generated by the client and forwarded as `X-Request-ID`, so one user action can be followed across both logs.
* A redaction layer masks keys such as `password`, `token`, `authorization`, `cookie`, `secret_key` and any JWT- or `Bearer`-looking string before anything is written.

Example:
```json
{"ts": "2026-12-11T09:52:05.984+00:00", "level": "WARNING", "logger": "leave_api.leaves", "message": "Ownership violation", "event": "authz.ownership_denied", "actor_id": 2, "leave_id": 4, "request_id": "399777dfd3b24ca291c1f9a3aa332380"}
```

## 12. Tests (pytest)

```bash
# from the project root (virtual environment active)
pytest -v                                   # whole suite: API + Client (74 tests)
pytest -v api_app/tests/test_permissions.py # one file
pytest -q                                   # concise
# or per app:
cd api_app && pytest -v
cd client_app && pytest -v                  # needs the API package installed/importable (same venv)
```

No server needs to be started. Each test builds a fresh app with an **in-memory SQLite database** and an empty cache (never the development database), with predictable users created by fixtures in `tests/conftest.py`. The client tests route the client's API calls into a real in-process API app (no mocking of the API or the database).

| File | Covers |
|---|---|
| `api_app/tests/test_models.py` | tables, FK, bidirectional relationship, unique email, hashing, DB check constraints |
| `api_app/tests/test_auth.py` | valid/invalid login, uniform error, inactive users, missing/invalid/expired/revoked tokens, no secrets in logs |
| `api_app/tests/test_leaves_api.py` | create/list/get/update/put/cancel, missing fields, invalid date range/format/type, protected fields, overlap, state rules |
| `api_app/tests/test_permissions.py` | own-only lists, ID tampering (404), cannot edit/cancel others, cannot approve/reject (403, status unchanged), admin sees all, filters, approve/reject, decided is final, invalid status values, history |
| `api_app/tests/test_cache.py` | MISS→HIT, invalidation after create/update/decision, per-employee scoping, login never cached |
| `client_app/tests/test_client_routes.py` | redirects/401 when unauthenticated, AJAX login keeps token server-side, HttpOnly cookie, invalid login, CSRF enforcement, AJAX CRUD, API 403 relayed, admin decision, logout clears session, expired token, API outage |

Latest run output: `docs/test_results.txt`.

## 13. Demo checklist

See `docs/DEMO_GUIDE.md` for a step-by-step script covering every item of the evaluation checklist (which screenshots / recording segments to capture).

## 14. Project structure

```
leave_management/
├── api_app/
│   ├── leave_api/            __init__ (factory), config, extensions, models, errors, logging_config, cli
│   │   ├── routes/           auth, leaves, employees, health
│   │   ├── services/         leave_service (business rules), cache_service
│   │   └── utils/            security (JWT + role decorators), validators
│   ├── migrations/           Alembic (Flask-Migrate)
│   ├── scripts/demo_cache.py
│   ├── tests/
│   ├── run.py  requirements.txt  pytest.ini  .env.example
├── client_app/
│   ├── leave_client/         __init__ (factory), config, api_client, auth, logging_config
│   │   ├── routes/           pages (HTML), ajax (JSON proxy routes)
│   │   ├── templates/        base, login, employee_dashboard, admin_dashboard, partials
│   │   └── static/           css/, js/ (common, login, employee, admin), vendor/
│   ├── tests/
│   ├── run.py  requirements.txt  pytest.ini  .env.example
├── docs/                     DEMO_GUIDE.md, test_results.txt
├── pytest.ini  requirements-dev.txt  .gitignore  README.md
```

## 15. Troubleshooting

* **“The leave service is unavailable”** – the API is not running or `API_BASE_URL` is wrong.
* **Logged out after restarting** – you did not set `SECRET_KEY`/`JWT_SECRET_KEY`/`CLIENT_SECRET_KEY`, so random ones were generated.
* **`no such table`** – run `flask --app run db upgrade` inside `api_app`.
* **Using MySQL** – `pip install pymysql`, set `DATABASE_URL=mysql+pymysql://user:pass@host/db`, then `flask --app run db upgrade`.
