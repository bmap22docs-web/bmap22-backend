# BMAP22 Backend

Python 3.12-compatible FastAPI backend for the BMAP22 Client/Expert work marketplace. The service is designed to power the existing native Android application while preserving its local-first behavior during staged integration.

> **Implementation status:** This repository contains a working backend foundation with authentication, profiles, jobs, applications, projects, milestones, persistent messaging and WebSocket messaging. Gmail delivery, object storage, push notifications, payments, and multi-instance WebSocket fan-out require external provider configuration and are not represented as successful when unconfigured.

## Technology

- Python 3.12+
- FastAPI and Uvicorn
- Pydantic v2 settings and schemas
- SQLAlchemy 2.x
- Alembic migrations
- PostgreSQL through Supabase; SQLite for local development and tests
- psycopg 3
- Argon2id password hashing
- JWT access tokens with rotating, hashed refresh tokens
- HTTPX for provider APIs and Gmail API HTTPS calls

## Quick start

```bash
git clone https://github.com/bmap22docs-web/bmap22-backend.git
cd bmap22-backend
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open the interactive OpenAPI documentation at `http://127.0.0.1:8000/docs` or the ReDoc view at `http://127.0.0.1:8000/redoc`.

In development, the application creates missing SQLite tables automatically. Production deployments must use Alembic migrations and must not depend on `create_all`.

## API conventions

The versioned API prefix is `/api/v1`. Protected HTTP endpoints use:

```http
Authorization: Bearer <access_token>
Content-Type: application/json
```

Successful JSON timestamps are ISO 8601 values. IDs are UUID strings. Monetary values are integer minor units, for example `12500` means 125.00 in the selected currency. API errors use FastAPI’s standard shape:

```json
{"detail":"Human-readable error description"}
```

The access token lifetime defaults to 15 minutes. Refresh tokens default to 30 days, are stored only as SHA-256 hashes, and are rotated on every successful refresh.

## Complete endpoint reference

### System

| Method | Path | Auth | Purpose |
|---|---|---:|---|
| GET | `/` | No | API name, version and documentation links |
| GET | `/healthz` | No | Service/configuration health summary |
| GET | `/docs` | No | Swagger UI |
| GET | `/redoc` | No | ReDoc API documentation |

### Authentication

| Method | Path | Auth | Purpose |
|---|---|---:|---|
| POST | `/api/v1/auth/register` | No | Create an unverified Client or Expert account |
| GET | `/api/v1/auth/verify-email?token=...` | No | Consume a single-use email-verification token |
| POST | `/api/v1/auth/resend-verification` | No | Request another verification email |
| POST | `/api/v1/auth/login` | No | Login only after email verification |
| POST | `/api/v1/auth/refresh?refresh_token=...` | No | Rotate a refresh token and issue a new access token |
| POST | `/api/v1/auth/logout?refresh_token=...` | No | Revoke one refresh-token session |
| POST | `/api/v1/auth/logout-all` | Bearer | Revoke every active refresh-token session |
| POST | `/api/v1/auth/password-reset/request` | No | Request an expiring password-reset email |
| POST | `/api/v1/auth/password-reset/confirm` | No | Consume a reset token and revoke existing sessions |
| POST | `/api/v1/auth/magic-link/request` | No | Request an Android deep-link sign-in email |
| POST | `/api/v1/auth/magic-link/consume` | No | Consume a magic link and issue tokens |
| POST | `/api/v1/auth/google?id_token=...` | No | Validate a Google ID token and sign in |
| GET | `/api/v1/auth/me` | Bearer | Return the authenticated account and profile |

Registration returns a user record and delivery status, not an access token. Accounts remain unable to log in until verified. If Gmail is not configured, `verification_email_sent` is `false`; the backend does not claim that an email was sent.

Example registration request:

```json
{
  "email": "person@example.com",
  "password": "A-strong-password-123!",
  "full_name": "BMAP User",
  "mode": "expert"
}
```

### Profiles

| Method | Path | Auth | Purpose |
|---|---|---:|---|
| GET | `/api/v1/profiles/me` | Bearer | Read the current user’s profile |
| PATCH | `/api/v1/profiles/me` | Bearer | Update owned profile fields |

Supported profile fields include `full_name`, `username`, `headline`, `bio`, `location`, `skills` and `avatar_url`.

### Jobs

| Method | Path | Auth | Purpose |
|---|---|---:|---|
| GET | `/api/v1/jobs` | No | Search and filter open marketplace jobs |
| POST | `/api/v1/jobs` | Client Bearer | Create a job |
| GET | `/api/v1/jobs/{job_id}` | No | Read a job |
| PATCH | `/api/v1/jobs/{job_id}` | Owner Bearer | Update an owned job |
| DELETE | `/api/v1/jobs/{job_id}` | Owner Bearer | Close an owned job |

Job filters include search text, category, location, work mode, job type and status. Supported work modes are `remote`, `hybrid` and `onsite`. Supported job types are `freelance`, `employment` and `service`.

### Applications

| Method | Path | Auth | Purpose |
|---|---|---:|---|
| POST | `/api/v1/applications/jobs/{job_id}` | Expert Bearer | Apply to an open job once |
| GET | `/api/v1/applications/me` | Bearer | List the current Expert’s applications |
| GET | `/api/v1/applications/jobs/{job_id}` | Job owner/Admin | Review applicants for a job |
| PATCH | `/api/v1/applications/{application_id}/decision` | Job owner/Admin | Accept or reject an application |

Accepting an application creates one project for that application and changes the job status to `filled`. The database has a unique constraint preventing multiple projects for the same application.

### Projects and milestones

| Method | Path | Auth | Purpose |
|---|---|---:|---|
| GET | `/api/v1/projects` | Bearer | List projects for the current participant |
| GET | `/api/v1/projects/{project_id}` | Participant/Admin | Read a project |
| PATCH | `/api/v1/projects/{project_id}` | Participant | Update progress, status or deadline |
| GET | `/api/v1/projects/{project_id}/milestones` | Participant | List milestones |
| POST | `/api/v1/projects/{project_id}/milestones` | Participant | Create a milestone |
| PATCH | `/api/v1/projects/{project_id}/milestones/{milestone_id}` | Participant | Update a milestone |
| GET | `/api/v1/projects/{project_id}/activity` | Participant | Read project activity history |

Project statuses are `active`, `paused`, `completed` and `cancelled`. Milestone statuses are `pending`, `in_progress`, `completed` and `cancelled`. Only the client can close or cancel a project, while both participants can update progress and milestones.

### Messaging

| Method | Path | Auth | Purpose |
|---|---|---:|---|
| POST | `/api/v1/conversations` | Bearer | Create a participant conversation, optionally linked to a project |
| GET | `/api/v1/conversations` | Bearer | List conversations for the current user |
| GET | `/api/v1/conversations/{conversation_id}/messages` | Participant | Read persistent message history |
| POST | `/api/v1/conversations/{conversation_id}/messages` | Participant | Persist a message or media reference |
| POST | `/api/v1/conversations/{conversation_id}/read` | Participant | Mark the conversation read |
| GET | `/api/v1/conversations/{conversation_id}/unread` | Participant | Return unread count |
| WebSocket | `/api/v1/ws/conversations/{conversation_id}?token=...` | Access token query parameter | Real-time message connection |

Messages support `text`, `attachment` and `voice_note` types. `attachment_url` and `voice_note_url` are metadata references; permanent object storage must be configured before production uploads are enabled. `client_message_id` makes Android retry operations idempotent.

WebSocket client events:

```json
{"type":"message","message":{"body":"Hello","message_type":"text","client_message_id":"local-123"}}
```

```json
{"type":"read"}
```

The server emits `connected`, `accepted`, `message` and `error` events. WebSocket connections are currently managed in process; multi-instance deployment requires shared pub/sub for cross-instance fan-out.

### Reports and legal pages

| Method | Path | Auth | Purpose |
|---|---|---:|---|
| POST | `/api/v1/reports` | Bearer | Submit a report against supported target types |
| GET | `/legal/privacy-policy` | No | Public privacy page |
| GET | `/legal/terms-and-conditions` | No | Public terms page |
| GET | `/legal/community-guidelines` | No | Public community guidelines |
| GET | `/legal/safety-and-reporting` | No | Public safety/reporting page |
| GET | `/legal/payments-and-refunds` | No | Public payments/refunds page |
| GET | `/legal/account-deletion` | No | Public account-deletion page |

## Configuration

Copy `.env.example` to `.env` for local development. Never commit `.env` or provider secrets.

| Variable | Required | Description |
|---|---:|---|
| `ENVIRONMENT` | Yes | `development` or `production` |
| `DATABASE_URL` | Yes | SQLite locally; Supabase PostgreSQL in production |
| `JWT_SECRET` | Yes | Random secret, at least 32 characters in production |
| `JWT_ALGORITHM` | No | Defaults to `HS256` |
| `ACCESS_TOKEN_MINUTES` | No | Defaults to `15` |
| `REFRESH_TOKEN_DAYS` | No | Defaults to `30` |
| `CORS_ORIGINS` | Yes | Comma-separated allowed origins |
| `PUBLIC_BASE_URL` | Yes | Public HTTPS API URL used in email links |
| `ANDROID_MAGIC_LINK_BASE_URL` | Yes | BMAP22 Android deep-link base |
| `GOOGLE_CLIENT_ID` | Optional | Google OAuth audience/client ID |
| `GMAIL_SENDER_EMAIL` | Optional | Gmail account used to send messages |
| `GMAIL_OAUTH_CLIENT_ID` | Optional | Gmail OAuth client ID |
| `GMAIL_OAUTH_CLIENT_SECRET` | Optional | Gmail OAuth client secret |
| `GMAIL_OAUTH_REFRESH_TOKEN` | Optional | Gmail OAuth refresh token |
| `STORAGE_PROVIDER` | No | Defaults to `unconfigured` |
| `PAYMENT_PROVIDER` | No | Defaults to `unconfigured` |
| `COMMISSION_BPS` | No | Configurable proposed fee; defaults to 300 basis points |
| `FOUNDING_USER_LIMIT` | No | Configurable qualifying-user limit; defaults to 500 |

## Supabase PostgreSQL setup

1. Create a Supabase project and keep the database in the intended production region.
2. In Supabase, copy the pooled or direct PostgreSQL connection string and set it as Render’s `DATABASE_URL`. Use the SQLAlchemy-compatible `postgresql+psycopg://` scheme where needed.
3. Do not enable Supabase Auth or Supabase Edge Functions for this backend. Authentication is implemented by this FastAPI service.
4. Run migrations from a controlled deployment environment:

```bash
. .venv/bin/activate
alembic upgrade head
```

5. Never run `alembic downgrade` or destructive reset commands against production without a reviewed migration plan.

The migration history currently includes the initial account/job schema, authentication token storage, projects/milestones/activity and persistent messaging tables.

## Gmail API setup

The backend uses Gmail’s HTTPS API endpoint:

```text
https://gmail.googleapis.com/gmail/v1/users/me/messages/send
```

It does not use SMTP, Brevo or Gmail SMTP ports.

1. Create or select a Google Cloud project.
2. Enable the Gmail API.
3. Create an OAuth client for the sender account and obtain a refresh token with permission to send mail.
4. Set the four Gmail variables in Render or the local environment.
5. Keep all client secrets and refresh tokens outside source control.
6. Test verification and password-reset delivery only after the credentials are configured.

Without valid Gmail credentials, the API returns delivery status as false or leaves it unset and never reports a successful send.

## Render deployment

Create a Render **Python Web Service** connected to the GitHub repository.

Recommended settings:

```text
Build Command: pip install -r requirements.txt
Start Command: uvicorn app.main:app --host 0.0.0.0 --port $PORT
Health Check Path: /healthz
```

Set the following production environment variables in Render:

- `ENVIRONMENT=production`
- `DATABASE_URL=<Supabase PostgreSQL URL>`
- `JWT_SECRET=<unique random 32+ character secret>`
- `CORS_ORIGINS=<Android/web origins as appropriate>`
- `PUBLIC_BASE_URL=https://<render-service>.onrender.com`
- `ANDROID_MAGIC_LINK_BASE_URL=bmap22://auth/magic-link`
- Provider variables only after the corresponding external service has been configured.

Run the migration as a deployment/release step before routing production traffic:

```bash
alembic upgrade head
```

The production configuration validator rejects the development JWT secret and non-PostgreSQL database URLs. Render’s free tier may sleep when idle and is not suitable for guaranteed always-on WebSocket availability. Multi-instance real-time messaging also needs a shared pub/sub service.

`GET /healthz` performs a lightweight `SELECT 1` using the configured SQLAlchemy engine. A successful query returns HTTP 200 with `"status": "ok"` and `"database": "connected"`. If the database cannot be reached or the query fails, it returns HTTP 503 with `"status": "unhealthy"` and `"database": "unavailable"`; connection strings and driver error details are never returned.

## Android integration

The existing app can remain local-first while integration is introduced screen by screen. See [`docs/ANDROID_INTEGRATION.md`](docs/ANDROID_INTEGRATION.md) for the staged plan.

Recommended Android flow:

1. Store access and refresh tokens only in secure Android storage.
2. Register and show an email-verification state before attempting login.
3. Send the access token as a Bearer token for protected REST calls.
4. On a `401`, rotate the refresh token once, retry the request once, then force logout if rotation fails.
5. Use the WebSocket endpoint only after REST authentication succeeds.
6. Keep local jobs, posts, applications and messages until a deliberate synchronization strategy is implemented.
7. Treat false/unset provider delivery fields as not delivered; do not show a fake success state.

## Development and tests

Run the test suite:

```bash
. .venv/bin/activate
PYTHONPATH=. pytest -q
```

The current tests cover health/legal routes, registration and verification gating, login, profile ownership, jobs, duplicate applications, application acceptance, projects, milestones, activity, conversations, persistent messages, idempotent retries, unread counts and read receipts.

## External dependencies and known limitations

- Gmail OAuth credentials are required for actual email delivery.
- S3-compatible object storage is not yet connected; media fields currently store references only.
- FCM HTTP v1 push delivery is not yet connected.
- No payment provider is connected; no transaction is marked successful by this backend.
- WebRTC signalling and TURN infrastructure are not yet implemented.
- WebSocket fan-out is process-local and needs Redis or equivalent for multiple service instances.
- Community posts/comments, administration/audit APIs and full moderation workflows remain future implementation stages.
- `/healthz` verifies database connectivity with `SELECT 1`, but it does not replace deeper application-level monitoring or migration checks.

## Repository hygiene

The repository intentionally excludes `.env`, databases, `.venv`, Python caches, IDE files and test artifacts through `.gitignore`. Review migrations before production deployment and never commit credentials, refresh tokens or OAuth secrets.
