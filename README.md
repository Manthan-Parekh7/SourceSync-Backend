# SourceSync

**GitHub repository monitoring and event synchronization service for the SourceNode platform.**

SourceSync receives GitHub webhook events, processes them asynchronously via Celery workers, stores repository activity in PostgreSQL, and exposes REST APIs for retrieving the event timeline.

---

## Architecture

```
┌────────────┐       ┌──────────────┐       ┌───────┐       ┌──────────────┐
│   GitHub    │──────▶│  Webhook API │──────▶│ Redis │──────▶│ Celery Worker│
│  Webhooks  │       │  (FastAPI)   │       │ Queue │       │  (Processor) │
└────────────┘       └──────────────┘       └───────┘       └──────┬───────┘
                            │                                      │
                            ▼                                      ▼
                     ┌──────────────┐                       ┌─────────────┐
                     │  REST APIs   │◀──────────────────────│ PostgreSQL  │
                     │  /repos      │                       │  (Storage)  │
                     │  /events     │                       └─────────────┘
                     └──────────────┘
```

### Layers

| Layer           | Responsibility                                   |
| --------------- | ------------------------------------------------ |
| **API**         | Thin FastAPI routes — validation & serialization |
| **Service**     | Business logic, orchestration                    |
| **Data**        | SQLAlchemy models, DB session management         |
| **Worker**      | Celery tasks for async event processing          |
| **Processor**   | Event-type-specific payload extraction           |
| **Integration** | GitHub REST API client via httpx                 |

---

## Quick Start

### Prerequisites

- Docker & Docker Compose
- (Optional) Python 3.11+ for local development

### 1. Clone & configure

```bash
cd sourcesync
cp .env.example .env
# Edit .env with your GitHub token and webhook secret
```

### 2. Run with Docker Compose

```bash
docker-compose up --build
```

This starts four containers:

| Service             | Port |
| ------------------- | ---- |
| `sourcesync-api`    | 8000 |
| `sourcesync-worker` | —    |
| `postgres`          | 5432 |
| `redis`             | 6379 |

### 3. Verify

```bash
curl http://localhost:8000/health
# {"status": "ok", "service": "SourceSync"}
```

API docs: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## Local Development (without Docker)

```bash
cd sourcesync
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS/Linux

pip install -r requirements.txt

# Start API
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Start Celery worker (separate terminal)
celery -A app.workers.celery_app:celery_app worker --loglevel=info --queues=sourcesync_events
```

> Requires a running PostgreSQL and Redis instance. Update `.env` accordingly.

---

## API Endpoints

### Health
| Method | Path      | Description    |
| ------ | --------- | -------------- |
| GET    | `/health` | Service health |

### Repositories (owner-scoped)
| Method | Path               | Description                                      |
| ------ | ------------------ | ------------------------------------------------ |
| GET    | `/repos`           | List repositories for the authenticated org      |
| GET    | `/repos/{repo_id}` | Get repository details (must belong to the org)  |
| DELETE | `/repos/{repo_id}` | Disconnect a repository (must belong to the org) |

### Webhooks
| Method | Path               | Description             |
| ------ | ------------------ | ----------------------- |
| POST   | `/webhooks/github` | Receive GitHub webhooks |

### GitHub App
| Method | Path                    | Description                                                      |
| ------ | ----------------------- | ---------------------------------------------------------------- |
| POST   | `/github/install`       | Redirects to GitHub App install URL with `state=orgId`           |
| GET    | `/github/install`       | Returns install URL with `state=orgId` (JSON helper/testing)     |
| GET    | `/github/callback`      | Binds installation_id to org/user_id, then redirects to frontend |
| GET    | `/github/installations` | List saved installations for the authenticated org               |
| GET    | `/github/repos`         | List repositories visible to an installation (auth)              |
| POST   | `/github/repos/connect` | Track a repo via the installation token (OWNER required)         |
| POST   | `/session`              | Validate auth token and return session context                   |

> GitHub App install endpoints require the caller’s auth token role to be `OWNER` (case-insensitive).

Auth for GitHub App endpoints: send the `authToken` cookie (browser) or `X-Auth-Token` header containing a JWT with `orgId`, `userId`, and `role`.

Canonical flow:
1) Frontend triggers **POST /github/install** with auth → API redirects user to GitHub install page (state=orgId).  
2) GitHub App settings: **Callback URL** → `https://<public-host>/github/callback`; **Webhook URL** → `https://<public-host>/webhooks/github`.  
3) GitHub redirects to `/github/callback?installation_id=<id>&state=<orgId>` → API upserts the row and redirects to `FRONTEND_REDIRECT_URL` with `installation_id` (+ `account_login`).  
4) Verify with **GET /github/installations** (auth).  
5) List repos via **GET /github/repos?installation_id=<id>`** (auth).  
6) Track a repo via **POST /github/repos/connect** with `{installation_id, owner, repo_name}` (auth).

### Activity
| Method | Path                      | Description              |
| ------ | ------------------------- | ------------------------ |
| GET    | `/repos/{repo_id}/events` | Repository activity feed |

---

## Database Migrations

```bash
# Generate a new migration
alembic revision --autogenerate -m "description"

# Apply migrations
alembic upgrade head
```

---

## Running Tests

```bash
pytest -v --cov=app
```

---

## Project Structure

```
sourcesync/
├── app/
│   ├── main.py                     # FastAPI application factory
│   ├── core/
│   │   ├── config.py               # Pydantic settings
│   │   ├── logging.py              # structlog configuration
│   │   └── security.py             # HMAC helpers
│   ├── api/routes/
│   │   ├── repo_routes.py          # GET/DELETE /repos
│   │   ├── webhook_routes.py       # POST /webhooks/github
│   │   └── activity_routes.py      # GET /repos/{id}/events
│   ├── db/
│   │   ├── base.py                 # DeclarativeBase
│   │   └── session.py              # Engine & session factory
│   ├── models/
│   │   ├── repository.py           # Repository ORM model
│   │   └── repo_event.py           # RepoEvent ORM model
│   ├── schemas/
│   │   ├── repository_schema.py    # Pydantic request/response
│   │   └── event_schema.py         # Event DTOs
│   ├── services/
│   │   ├── repo_service.py         # Repository business logic
│   │   ├── github_service.py       # GitHub orchestration
│   │   ├── webhook_service.py      # Signature verify + enqueue
│   │   └── event_service.py        # Event storage & queries
│   ├── processors/
│   │   ├── push_processor.py       # Push event extraction
│   │   ├── pull_request_processor.py
│   │   └── issue_processor.py
│   ├── workers/
│   │   ├── celery_app.py           # Celery configuration
│   │   └── event_worker.py         # Celery task definitions
│   ├── integrations/
│   │   └── github_client.py        # httpx GitHub REST client
│   └── utils/
│       ├── signature_verifier.py   # HMAC-SHA256 verification
│       └── repo_parser.py          # GitHub URL parser
├── tests/
│   ├── conftest.py                 # Fixtures (in-memory DB, TestClient)
│   ├── test_api.py                 # API integration tests
│   ├── test_services.py            # Service unit tests
│   ├── test_processors.py          # Processor unit tests
│   ├── test_repo_parser.py         # URL parser tests
│   └── test_signature_verifier.py  # Signature tests
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
├── docker/
│   └── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── alembic.ini
├── pytest.ini
├── .env.example
└── .gitignore
```

---

## Design Decisions

- **Thin routes**: All business logic lives in the service layer — routes only validate/serialize.
- **Dependency injection**: DB sessions and services are injected via FastAPI `Depends`.
- **Async webhook ingestion**: The webhook endpoint verifies the signature, enqueues to Redis, and returns 200 immediately.
- **Idempotent connect**: Connecting the same repo URL twice returns the existing record.
- **HMAC-SHA256**: All webhook payloads are verified using `hmac.compare_digest` (constant-time).
- **Structured logging**: Every significant action is logged via structlog with machine-parseable context.

---

## Future Extensions

- Notification service (Slack, email)
- Repository analytics dashboard
- Branch graph visualization
- User-scoped event filtering
- Real-time WebSocket notifications

---

## License

Internal — SourceNode Platform

https://github.com/settings/apps/sourcenode-github-app
