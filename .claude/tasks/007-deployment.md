# 007 Deployment and final pass

## Decisions
- Docker image (non-root, locked dependencies without dev tools, `--proxy-headers` so per-IP
  rate limits see the client behind Render's proxy), `render.yaml` Blueprint, CI workflow
  (ruff, tests on SQLite and PostgreSQL), manual `migrate` workflow.
- Migrations are not run at start: Render's free tier has no pre-deploy command and DDL needs
  Supabase's direct or session connection, not the transaction pooler.
- `scripts/supabase_rls.sql`: RLS on every table with no policies, so the public anon key
  reaches nothing; the backend's database role bypasses RLS.
- Not done on purpose: Supabase Realtime authorization for guests (needs a JWT per guest and
  policies on `realtime.messages`). Private data is delivered over HTTP; the private topics
  exist so the contract does not change when that is added.

## Verification
- Full suite and ruff green (SQLite). Alembic upgrade on an empty file database, real Uvicorn
  run through create room, join, character, adventure start, map change, combat, reconnect:
  no 5xx. Docker image built, runs as a non-root user, `/health` 200, `/health/ready` 503
  when the database is unreachable.
- **Not run:** the suite and migrations against a real PostgreSQL/Supabase server (none
  available here); the CI workflow does this on GitHub.

## Handover
**Summary.** Deployment files and docs. **Database.** none. **API.** none.
**Frontend.** Needs the API URL, `FRONTEND_ORIGIN` set to its origin, `/assets` hosting.
**Future.** Guest Realtime JWTs, shared rate limiter, second adventure.
