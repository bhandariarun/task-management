# Task Management API

A production-quality REST API for managing users, tasks, and role-based access control (RBAC), built with **FastAPI**, **PostgreSQL**, **SQLAlchemy 2.x (async)**, **Alembic**, and **Docker**.

---

## Table of Contents

- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Database Design](#database-design)
- [RBAC — Role Permissions](#rbac--role-permissions)
- [API Endpoints](#api-endpoints)
- [Setup Instructions](#setup-instructions)
  - [Option A — Docker Compose (recommended)](#option-a--docker-compose-recommended)
  - [Option B — Local Development](#option-b--local-development)
- [Environment Variables](#environment-variables)
- [Running Tests](#running-tests)
- [API Usage Guide](#api-usage-guide)
- [Status Workflow](#status-workflow)
- [Assumptions & Limitations](#assumptions--limitations)

---

## Architecture

```
Client
  └── FastAPI (app/main.py)
        ├── /api/v1/auth     → Authentication (register, login)
        ├── /api/v1/users    → User management (ADMIN only)
        └── /api/v1/tasks    → Task CRUD + assignment
              │
              ├── app/api/deps.py        ← JWT validation, role guards
              ├── app/services/          ← Business logic (no logic in routes)
              ├── app/models/            ← SQLAlchemy ORM models
              ├── app/schemas/           ← Pydantic v2 request/response models
              └── app/db/session.py      ← Async SQLAlchemy engine
                        │
                  PostgreSQL (via asyncpg)
```

**Key design decisions:**
- All business logic lives in `services/` — routes are thin and only handle HTTP concerns
- Authorization is enforced in `app/api/deps.py` via a single reusable `require_role()` factory
- The status workflow rule (`COMPLETED → PENDING` is blocked) is validated in the service layer
- Async throughout — all DB calls use `await`

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Framework | FastAPI 0.115 |
| Language | Python 3.12 |
| Database | PostgreSQL 16 |
| ORM | SQLAlchemy 2.x (async) |
| Driver | asyncpg |
| Migrations | Alembic |
| Auth | JWT via python-jose + passlib bcrypt |
| Validation | Pydantic v2 |
| Containerisation | Docker + Docker Compose |
| Testing | pytest + pytest-asyncio + httpx |

---

## Project Structure

```
task-management/
├── app/
│   ├── api/
│   │   ├── deps.py              # get_current_user, require_role() factory
│   │   └── v1/
│   │       ├── auth.py          # POST /auth/register, /auth/login
│   │       ├── users.py         # GET  /users
│   │       └── tasks.py         # CRUD /tasks + /tasks/{id}/assign
│   ├── core/
│   │   ├── config.py            # Pydantic Settings (reads .env)
│   │   ├── security.py          # JWT encode/decode, bcrypt hashing
│   │   └── exceptions.py        # Reusable HTTP exception helpers
│   ├── db/
│   │   ├── base.py              # DeclarativeBase, UUID + Timestamp mixins
│   │   └── session.py           # Async engine, AsyncSession, get_db()
│   ├── models/
│   │   ├── role.py              # Role model (RoleName enum)
│   │   ├── user.py              # User model
│   │   └── task.py              # Task model (TaskStatus enum)
│   ├── schemas/
│   │   ├── auth.py              # RegisterRequest, LoginRequest, TokenResponse
│   │   ├── user.py              # UserOut, PaginatedUsersOut
│   │   └── task.py              # TaskCreate, TaskUpdate, TaskOut, PaginatedTasksOut
│   ├── services/
│   │   ├── auth_service.py      # register_user, login_user
│   │   ├── user_service.py      # list_users
│   │   └── task_service.py      # Full CRUD + assign + status workflow
│   ├── utils/
│   │   ├── pagination.py        # paginate() helper
│   │   └── responses.py        # success_response / error_response helpers
│   └── main.py                  # App factory, router registration, lifespan
├── alembic/
│   ├── env.py                   # Async Alembic env
│   ├── script.py.mako
│   └── versions/
│       └── 001_initial.py       # Creates all tables + seeds roles
├── tests/
│   ├── conftest.py              # Fixtures (SQLite test DB, client, helpers)
│   ├── test_auth.py
│   ├── test_tasks.py
│   └── test_rbac.py
├── .env.example
├── alembic.ini
├── docker-compose.yml
├── Dockerfile
├── pytest.ini
└── requirements.txt
```

---

## Database Design

```
┌──────────┐         ┌──────────────┐         ┌──────────┐
│  roles   │         │    users     │         │  tasks   │
├──────────┤         ├──────────────┤         ├──────────┤
│ id (PK)  │◄────────│ role_id (FK) │    ┌────│ id (PK)  │
│ name     │         │ id (PK)      │◄───┘    │ title    │
└──────────┘         │ email        │◄───┐    │ description│
                     │ hashed_pw    │    └────│ created_by│
                     │ full_name    │◄───┐    │ assigned_to│
                     │ is_active    │    └────│ status   │
                     │ created_at   │         │ due_date │
                     │ updated_at   │         │ created_at│
                     └──────────────┘         │ updated_at│
                                              └──────────┘
```

### Relationships
- `users.role_id → roles.id` (RESTRICT on delete)
- `tasks.created_by → users.id` (CASCADE on delete)
- `tasks.assigned_to → users.id` (SET NULL on delete)

---

## RBAC — Role Permissions

| Action | ADMIN | MANAGER | USER |
|--------|:-----:|:-------:|:----:|
| List all users | ok | no | no |
| Create task | ok | ok | no |
| View all tasks | ok | no | no |
| View own created/assigned tasks | ok | ok | no |
| View own assigned tasks only | ok | ok | ok |
| Update any task | ok | no | no |
| Update own task (any field) | ok | ok | no |
| Update own task status only | ok | ok | ok |
| Assign task to user | ok | ok | no |
| Delete task | ok | no | no |

---

## API Endpoints

### Authentication
| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `POST` | `/api/v1/auth/register` | No | Register a new user (gets USER role) |
| `POST` | `/api/v1/auth/login` | No | Login and receive JWT token |

### Users
| Method | Path | Auth | Role |
|--------|------|------|------|
| `GET` | `/api/v1/users` | Yes | ADMIN |

### Tasks
| Method | Path | Auth | Role |
|--------|------|------|------|
| `POST` | `/api/v1/tasks` | Yes | ADMIN, MANAGER |
| `GET` | `/api/v1/tasks` | Yes | All (role-scoped) |
| `GET` | `/api/v1/tasks/{id}` | Yes | All (role-scoped) |
| `PATCH` | `/api/v1/tasks/{id}` | Yes | All (role-restricted fields) |
| `DELETE` | `/api/v1/tasks/{id}` | Yes | ADMIN |
| `POST` | `/api/v1/tasks/{id}/assign` | Yes | ADMIN, MANAGER |

**Query parameters for `GET /api/v1/tasks`:**
- `page` (int, default: 1)
- `size` (int, default: 20, max: 100)
- `status` — filter by `PENDING`, `IN_PROGRESS`, or `COMPLETED`
- `assigned_to` — filter by user UUID
- `search` — full-text search on title and description

### Health
| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | App info + docs link |
| `GET` | `/health` | Health check |

---

## Setup Instructions

### Option A — Docker Compose (recommended)

**Prerequisites:** Docker and Docker Compose installed.

```bash
# 1. Clone the repository
git clone <repo-url>
cd task-management

# 2. Start all services (PostgreSQL + FastAPI)
docker compose up --build

# 3. API is available at:
#    http://localhost:8000
#    http://localhost:8000/docs  (Swagger UI)
#    http://localhost:8000/redoc (ReDoc)
```

Alembic migrations (including role seeding) run automatically on startup.

---

### Option B — Local Development

**Prerequisites:** Python 3.12+, PostgreSQL running locally.

```bash
# 1. Clone the repository
git clone <repo-url>
cd task-management

# 2. Create and activate virtual environment
python -m venv venv
source venv/bin/activate        # Linux/macOS
# venv\Scripts\activate         # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env with your DATABASE_URL and SECRET_KEY

# 5. Create the database
psql -U postgres -c "CREATE DATABASE taskdb;"

# 6. Run migrations (creates tables + seeds roles)
alembic upgrade head

# 7. Start the development server
uvicorn app.main:app --reload --port 8000
```

---

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | Async PostgreSQL connection URL | `postgresql+asyncpg://postgres:postgres@localhost:5432/taskdb` |
| `SECRET_KEY` | JWT signing secret (change in production!) | `change-me-...` |
| `ALGORITHM` | JWT algorithm | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime in minutes | `60` |
| `APP_NAME` | Application name shown in Swagger | `Task Management API` |
| `APP_VERSION` | Application version | `1.0.0` |
| `DEBUG` | Enable SQLAlchemy query logging | `false` |

---

## Running Tests

Tests use an in-memory SQLite database — no PostgreSQL required.

```bash
# Install test dependencies (already in requirements.txt)
pip install -r requirements.txt

# Run all tests
pytest

# Run with verbose output
pytest -v

# Run a specific test file
pytest tests/test_rbac.py -v
```

---

## API Usage Guide

### 1. Register a user

```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "alice@example.com", "password": "SecurePass1", "full_name": "Alice"}'
```

### 2. Login

```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "alice@example.com", "password": "SecurePass1"}'
# Returns: {"access_token": "<JWT>", "token_type": "bearer", "expires_in": 3600}
```

### 3. Use the token

```bash
export TOKEN="<paste access_token here>"

# Create a task (ADMIN/MANAGER only)
curl -X POST http://localhost:8000/api/v1/tasks \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"title": "Fix the login bug", "description": "Urgent", "due_date": "2026-06-01T00:00:00Z"}'

# List tasks
curl http://localhost:8000/api/v1/tasks \
  -H "Authorization: Bearer $TOKEN"

# Filter by status
curl "http://localhost:8000/api/v1/tasks?status=PENDING&page=1&size=10" \
  -H "Authorization: Bearer $TOKEN"

# Update task status
curl -X PATCH http://localhost:8000/api/v1/tasks/<task-id> \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"status": "IN_PROGRESS"}'

# Assign task
curl -X POST http://localhost:8000/api/v1/tasks/<task-id>/assign \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "<user-uuid>"}'

# Delete task (ADMIN only)
curl -X DELETE http://localhost:8000/api/v1/tasks/<task-id> \
  -H "Authorization: Bearer $TOKEN"
```

> **Tip:** You can also use the interactive **Swagger UI** at `http://localhost:8000/docs` — click **Authorize**, paste your token, and test all endpoints directly.

---

## Status Workflow

```
PENDING ──► IN_PROGRESS ──► COMPLETED
   ▲              │
   │              ▼
   └────────── (blocked)
```

- Valid transitions: `PENDING → IN_PROGRESS`, `IN_PROGRESS → COMPLETED`, `PENDING → COMPLETED`
- **Blocked**: `COMPLETED → PENDING` returns `422 Unprocessable Entity`

---

## Assumptions & Limitations

1. **Role promotion** — There is no API endpoint to change a user's role (intentional; role management would typically be done by a super-admin via a separate admin interface or directly in the DB).
2. **Soft delete** — Tasks are hard-deleted. Soft delete could be added via an `is_deleted` flag if audit history is needed.
3. **Pagination** — All list endpoints are paginated with a maximum page size of 100 items.
4. **Password policy** — Minimum 8 characters, at least one letter and one digit.
5. **CORS** — Currently set to `allow_origins=["*"]` for development. Restrict in production.
6. **Tests use SQLite** — The test suite swaps PostgreSQL for SQLite (via `aiosqlite`) for simplicity. Some PostgreSQL-specific features (e.g., `ILIKE`) are tested via the API with SQLite-compatible equivalents.