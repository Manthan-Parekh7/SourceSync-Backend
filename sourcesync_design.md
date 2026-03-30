You are a senior backend engineer tasked with building a **production-ready microservice** called **SourceSync**.

SourceSync is a **GitHub repository monitoring and event synchronization service** that integrates GitHub activity into a platform called **SourceNode**.

The service receives GitHub webhook events, processes them asynchronously, stores repository activity, and exposes APIs for retrieving repository events.

Your task is to **generate a clean, scalable FastAPI microservice implementation with best practices**.

Follow this specification strictly.

---

SERVICE NAME

SourceSync

---

TECH STACK

Language:
Python 3.11+

Framework:
FastAPI

Database:
PostgreSQL

ORM:
SQLAlchemy 2.0

Migrations:
Alembic

Background Tasks:
Celery

Message Broker:
Redis

HTTP Client:
httpx

Validation:
Pydantic v2

Environment Configuration:
pydantic-settings

Logging:
structlog

Testing:
pytest

Containerization:
Docker + Docker Compose

---

ARCHITECTURE STYLE

Follow a **modular clean architecture**.

Separate layers:

API Layer
Service Layer
Data Layer
Worker Layer
Integration Layer
Utility Layer

Rules:

Routes should not contain business logic.
Services contain business logic.
Database models remain separate from schemas.
Background workers process webhook events.
Webhook endpoint must remain lightweight.

---

PROJECT STRUCTURE

Create the following structure.

sourcesync/

app/
main.py

core/
config.py
logging.py
security.py

api/
routes/
repo_routes.py
webhook_routes.py
activity_routes.py

db/
base.py
session.py

models/
repository.py
repo_event.py

schemas/
repository_schema.py
event_schema.py

services/
repo_service.py
github_service.py
webhook_service.py
event_service.py

processors/
push_processor.py
pull_request_processor.py
issue_processor.py

workers/
celery_app.py
event_worker.py

integrations/
github_client.py

utils/
signature_verifier.py
repo_parser.py

tests/

docker/
Dockerfile

docker-compose.yml

requirements.txt

.env.example

README.md

---

CORE FEATURES (VERSION 1)

Implement the following features.

1 Repository connection

Endpoint:

POST /repos/connect

Input:

{
"repo_url": "https://github.com/owner/repo"
}

Behavior:

Parse repository owner and name
Create webhook using GitHub API
Store repository in database

---

2 GitHub webhook ingestion

Endpoint:

POST /webhooks/github

Behavior:

Verify webhook signature
Read event type header
Push payload to Redis queue
Return HTTP 200 immediately

---

3 Event processing

Workers should process events asynchronously.

Supported events for v1:

push
pull_request
issues

Extract useful data and store event.

---

4 Activity feed

Endpoint:

GET /repos/{repo_id}/events

Return repository activity timeline.

---

DATABASE DESIGN

Table: repositories

id
owner
repo_name
repo_url
webhook_id
created_at

Table: repo_events

id
repository_id
event_type
actor
title
payload_json
created_at

---

WEBHOOK SECURITY

Implement GitHub webhook verification.

GitHub sends:

X-Hub-Signature-256

Use HMAC SHA256 verification.

Reject requests with invalid signature.

---

QUEUE SYSTEM

Use Redis + Celery.

Webhook endpoint should enqueue jobs.

Workers should process jobs.

---

GITHUB API INTEGRATION

Use GitHub REST API.

Create webhook:

POST /repos/{owner}/{repo}/hooks

Webhook config:

events:
push
pull_request
issues
release

Webhook URL:

/webhooks/github

---

LOGGING

Use structured logging with structlog.

Log:

incoming webhook
signature validation
event processing
errors
GitHub API responses

---

CONFIGURATION

Use Pydantic Settings.

Load environment variables from .env file.

Example variables:

APP_ENV
POSTGRES_HOST
POSTGRES_DB
POSTGRES_USER
POSTGRES_PASSWORD
REDIS_HOST
REDIS_PORT
GITHUB_TOKEN
GITHUB_WEBHOOK_SECRET

---

REQUIREMENTS.TXT

Include:

fastapi
uvicorn[standard]
sqlalchemy
psycopg2-binary
alembic
pydantic
pydantic-settings
redis
celery
httpx
python-dotenv
structlog
python-multipart
pytest

---

DOCKER SETUP

docker-compose should include:

sourcesync-api
sourcesync-worker
postgres
redis

API container runs FastAPI.

Worker container runs Celery worker.

---

CODING STANDARDS

Use Python type hints everywhere.

Use dependency injection for database sessions.

Write docstrings for functions.

Keep routes thin.

Handle exceptions gracefully.

Validate all input using Pydantic.

Use async endpoints for FastAPI routes.

---

IMPLEMENTATION ORDER

Generate code in this order.

1 requirements.txt
2 project structure
3 environment configuration
4 database connection
5 SQLAlchemy models
6 Pydantic schemas
7 GitHub API client
8 repository service
9 repository connection endpoint
10 webhook verification utility
11 webhook endpoint
12 Celery worker setup
13 event processors
14 event storage service
15 activity feed API
16 Docker setup
17 README instructions

---

FUTURE EXTENSIONS (Design for them but do not implement fully)

notification service
repository analytics
branch graph visualization
user event filtering
real-time websocket notifications

---

GOAL

Generate a **clean, production-ready, scalable FastAPI microservice** implementing the above architecture and features.

The code must be easy to extend and follow professional backend engineering practices.
