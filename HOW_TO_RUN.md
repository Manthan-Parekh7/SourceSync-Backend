# 🚀 How to Run SourceSync

## 1. Prerequisites

- **Python 3.10+**
- **Docker & Docker Compose** (Recommended)
- OR **PostgreSQL** and **Redis** installed locally

---

## 2. Configuration (`.env`)

Create a `.env` file in the root directory. Copy from `.env.example` if available.

```ini
APP_ENV=development
DEBUG=true

# Database
POSTGRES_USER=sourcesync
POSTGRES_PASSWORD=changeme
POSTGRES_DB=sourcesync
# Use 'localhost' for local, 'postgres' for Docker
POSTGRES_HOST=localhost
POSTGRES_PORT=5432

# Redis
# Use 'localhost' for local, 'redis' for Docker
REDIS_HOST=localhost
REDIS_PORT=6379

# GitHub (Optional for public polling, Required for Webhooks)
GITHUB_TOKEN=your_personal_access_token
GITHUB_WEBHOOK_SECRET=your_webhook_secret
GITHUB_APP_ID=123456
GITHUB_APP_NAME=your-github-app-name
GITHUB_APP_PRIVATE_KEY="-----BEGIN RSA PRIVATE KEY-----\\n...\\n-----END RSA PRIVATE KEY-----"
GITHUB_APP_PRIVATE_KEY_PATH=
WEBHOOK_BASE_URL=http://localhost:8000
```

---

## 3. Option A: Run via Docker Compose (Easiest)

This spins up the API, Worker (with Polling), Redis, and Postgres.

1.  **Start Services**:
    ```bash
    docker-compose up --build
    ```

2.  **Run Database Migrations (First Time Only)**:
    Open a new terminal while containers are running:
    ```bash
    # Execute migration inside the running API container
    docker-compose exec sourcesync-api alembic upgrade head
    ```

The API will be available at `http://localhost:8000`.

---

## 4. Option B: Run Locally

### Step 1: Install Dependencies
```bash
python -m venv venv
# Windows
.\venv\Scripts\activate
# Linux/Mac
source venv/bin/activate

pip install -r requirements.txt
```

### Step 2: Start Infrastructure
Ensure PostgreSQL and Redis are running locally.
Update `.env` to point to `localhost`.

### Step 3: Run Migrations
```bash
# Generate migrations (if you made model changes)
alembic revision --autogenerate -m "Add hybrid repo support"

# Apply migrations
alembic upgrade head
```

### Step 4: Start the API Server
```bash
uvicorn app.main:create_app --reload --port 8000
```
API Docs: [http://localhost:8000/docs](http://localhost:8000/docs)

### Step 5: Start the Worker (in a separate terminal)
This handles both **Event Processing** and **Public Repo Polling**.
```bash
celery -A app.workers.celery_app worker --beat --loglevel=info
```

---

## 5. Private Repositories (GitHub App)

Canonical flow (single set of endpoints):

1. **GitHub App settings**
    - Webhook URL: `https://<public-host>/webhooks/github` (ngrok: `https://<ngrok-id>.ngrok.io/webhooks/github` if you run `ngrok http 8000`).
    - Callback URL: `https://<public-host>/github/callback`.
    - Subscribe to: `installation`, `installation_repositories`, `push`, `pull_request` (or the events you need).

2. **Environment**
    - Set `GITHUB_APP_ID`, `GITHUB_APP_NAME`, and a private key (`GITHUB_APP_PRIVATE_KEY` or `GITHUB_APP_PRIVATE_KEY_PATH`).
    - Set `GITHUB_WEBHOOK_SECRET` to match the GitHub App.

3. **Start the stack**
    ```bash
    docker-compose up --build
    ```

4. **Install the app (adds state=orgId)**
    - Call `GET /github/install` with `authToken` cookie or `X-Auth-Token` header (JWT containing `orgId`, `userId`, `role`).
    - Follow the returned `install_url` to GitHub.

5. **Callback binds installation → org**
    - GitHub redirects to `/github/callback?installation_id=<id>&state=<orgId>`.
    - The API upserts the row with `user_id = orgId`.

6. **Verify + list repos**
    - `GET /github/installations` (auth) → should show your installation.
    - `GET /github/repos?installation_id=<id>` (auth) → repos visible to that installation.

7. **Track a repo**
    - `POST /github/repos/connect` with body `{ "installation_id": <id>, "owner": "org", "repo_name": "repo" }` (auth).
