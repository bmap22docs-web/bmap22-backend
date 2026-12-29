# BMAP22 backend

Python 3.12-compatible FastAPI backend foundation for the BMAP22 Client/Expert work marketplace.

## Implemented in this first stage

- Environment-based configuration for local SQLite and Supabase PostgreSQL.
- SQLAlchemy relational models for users, profiles, jobs, applications, refresh tokens and reports.
- Argon2id password hashing.
- JWT access tokens and rotating hashed refresh tokens.
- Registration, login, refresh and authenticated current-user endpoints.
- Client/Expert mode checks.
- Profile retrieval and ownership-checked updates.
- Job creation, search, filters, detail, ownership update and close operations.
- Duplicate-safe Expert job applications and Client application access.
- Authenticated reports for jobs, users, posts, comments, messages and applications.
- Public BMAP22-branded legal routes.
- Health endpoint and Render service descriptor.

## Run locally

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs`. Development mode creates the local SQLite schema automatically. Production must use Alembic migrations and a configured PostgreSQL database.

## Configuration boundaries

Gmail API, object storage, push delivery, payment provider, WebRTC signalling and cross-device messaging are intentionally not claimed as operational in this foundation. Their settings default to `unconfigured`. No payment, commission, email delivery or upload should be represented as successful until an approved provider is connected and tested.

## Android integration

The existing Android app remains local-first. See [`docs/ANDROID_INTEGRATION.md`](docs/ANDROID_INTEGRATION.md) for the staged transition plan. Existing local data must not be uploaded automatically or replaced without an explicit migration design.

## Deployment

Configure `DATABASE_URL`, `JWT_SECRET` and `CORS_ORIGINS` in Render. Use a managed Supabase PostgreSQL connection and run Alembic migrations before serving production traffic. Do not commit `.env` or provider secrets.
