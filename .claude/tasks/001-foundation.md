# 001 Foundation, models, migration, health

## Goal
A runnable app with config, errors, logging, async database, every table from the spec, an
Alembic baseline, health endpoints and a test harness.

## Scope
`app/core`, `app/db`, `app/models`, `app/realtime` (envelope, publisher), `UnitOfWork`,
`alembic`, `tests/conftest.py`, `/health`, `/health/ready`.

## Assumptions and decisions
- Repo root is the backend root. Python 3.12 via uv.
- Tests run on in-memory SQLite (JSON instead of JSONB, partial indexes work on both);
  `TEST_DATABASE_URL` runs the same suite on PostgreSQL. A test checks that Alembic builds the
  same schema as the models.
- `rooms.dm_participant_id` has no FK (rooms and participants point at each other); one DM per
  room is enforced by a partial unique index on `participants`.
- `campaigns.current_map_id` likewise has no FK.
- Extra columns beyond the spec: `rooms.event_seq`, `participants.left_at`,
  `campaigns.started_at`, `combats.turn_state`, `game_events.sequence`, `game_events.dm_only`.
- asyncpg on Supabase's transaction pooler needs prepared-statement caches off.

## Risks
Custom types must render without app imports in migrations (`render_item` in `alembic/env.py`).

## Checklist
- [x] Config, errors, logging, rate limiter, security helpers
- [x] Models and migration `0001`, drift test
- [x] UnitOfWork, publisher (Supabase and null), health endpoints
- [x] Tests green, ruff clean

## Handover
**Summary.** Foundation as above. **Database.** Migration `0001_initial_schema`.
**API.** `GET /api/v1/health`, `GET /api/v1/health/ready`. **Frontend.** None.
**Tests.** Health, readiness, migration drift.
**Future.** Postgres CI run.
