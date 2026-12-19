# Fantasy RPG Backend — Project Context

Backend for a small multiplayer fantasy RPG: one Dungeon Master (DM) and up to four guest
players per room. Guests have no accounts; a room code gets them in and an opaque bearer
token identifies them afterwards.

## This repo: `D-D-api`

**Scope = the FastAPI backend only**: API, services, repositories, PostgreSQL schema,
Supabase Realtime publishing, the starter adventure data. No UI. The repo root is the backend
root (`app/`, `alembic/`, `tests/`). The spec called the root `backend/`; it is the repo root
here, as in the reference project.

## Rules that shape everything

1. **The server is authoritative.** Dice, stats, HP, initiative, attacks and turn order are
   computed server-side; clients only ask.
2. **Persist first, then publish.** Realtime (Supabase Broadcast) notifies; PostgreSQL is the
   source of truth. Clients recover by fetching state and `GET /rooms/{id}/events?after=`.
3. **DM versus player** is enforced in the service layer on every protected action.
4. **Secrets are hashed.** DM PIN: Argon2id. Guest tokens and recovery codes: keyed SHA-256.
   Nothing secret is logged or returned twice.
5. **Smallest reliable implementation.** One monolith, no extra services.

## Sources of truth

| What | Where |
|---|---|
| Requirements | The "Backend Technical Specification — Multiplayer Fantasy RPG MVP" (distilled into [plan.md](plan.md), [architecture.md](architecture.md), [api-spec.md](api-spec.md)) |
| API contract | Live OpenAPI at `/docs`, plus [api-spec.md](api-spec.md) |
| Schema | SQLAlchemy models + Alembic, described in [database.md](database.md) |
| History and decisions | [tasks.md](tasks.md) and `.claude/tasks/NNN-*.md` |

When code and docs disagree, the code plus the task docs describe what exists.
