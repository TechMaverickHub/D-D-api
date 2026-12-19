# Fantasy RPG API

Backend for a small multiplayer fantasy RPG: one Dungeon Master (DM) and up to four guest
players per room. Guests join with a room code, no accounts. The server is authoritative for
dice, stats, HP, initiative and turn order, and keeps every game in PostgreSQL so a restarted
backend picks the campaign up where it was.

FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic, PostgreSQL (Supabase), Supabase Realtime
for notifications. Project docs are in [`.claude/`](.claude) (start with
[PROJECT.md](.claude/PROJECT.md), [architecture.md](.claude/architecture.md) and
[api-spec.md](.claude/api-spec.md)).

## Run locally

```powershell
uv sync
copy .env.example .env      # then fill APP_SECRET_KEY (32+ chars) and DATABASE_URL
uv run alembic upgrade head
uv run uvicorn app.main:create_app --factory --reload
```

`DATABASE_URL` may be a Supabase `postgresql://...` URL (the app switches it to asyncpg) or
`sqlite+aiosqlite:///./dev.db` for a throwaway local database. Swagger UI is at `/docs`; the
API is under `/api/v1`. Without `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` events are
simply not published (`NullPublisher`).

## How a game flows

1. DM `POST /rooms` (name, PIN) → room code, bearer token, one-time recovery code.
2. Players `POST /rooms/join` with the code → their own token and recovery code.
3. Each player `POST /rooms/{id}/characters`; stats, HP, armor and gear are generated.
4. DM `POST /rooms/{id}/start-adventure` → *The Whispering Woods* (5 maps, enemies, fog).
5. DM reveals fog, moves tokens, narrates; players move in exploration and roll dice.
6. DM activates a tactical map and `POST /rooms/{id}/combat/start`; initiative is rolled,
   then attack / move / defend / end-turn until victory, defeat or the DM ends it.
7. DM pauses, resumes, and finally ends the session.

Reconnect with `POST /rooms/{id}/reconnect` (bearer token, or participant id + recovery code
for a new token) to get a full snapshot; use `GET /rooms/{id}/events?after=` to catch up on
durable events. Realtime is only a notification; the database is the truth.

## Tests and lint

```powershell
uv run pytest -q            # in-memory SQLite, scripted dice, fake realtime publisher
uv run ruff check .
uv run ruff format --check .
```

To run the suite against PostgreSQL (as the CI does), point at a server whose database may be
wiped: `$env:TEST_DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/postgres"`.
One test checks that the Alembic revisions produce the same schema as the models.

## Deployment (Render + Supabase)

1. **Supabase**: create a project. Run the migration (below), then paste
   [`scripts/supabase_rls.sql`](scripts/supabase_rls.sql) in the SQL editor.
2. **Migrations** are a deliberate step, not part of app start. Run
   `uv run alembic upgrade head` with `DATABASE_URL` set to Supabase's *direct* or
   *session-pooler* string, or trigger the manual `migrate` GitHub workflow (secrets
   `MIGRATION_DATABASE_URL`, `APP_SECRET_KEY`). DDL does not work through the transaction
   pooler.
3. **Render**: create a Blueprint from `render.yaml` (Docker). Set `DATABASE_URL` (the
   transaction-pooler string is fine at runtime; the app disables prepared statements for it),
   `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` and `FRONTEND_ORIGIN`
   (comma-separated). `APP_SECRET_KEY` is generated; keep it stable, because it keys the
   token hashes (changing it signs everyone out).

Never put the service-role key in the frontend: only the backend publishes to Realtime.

### Free-tier limits

- Render's free web service sleeps after about 15 minutes without traffic; the first request
  afterwards takes tens of seconds (cold start). Clients should retry and then reconnect.
- Supabase's free projects pause after a week of inactivity and have connection limits.
- Rate limits are in memory and assume the single worker the free tier gives you.

## Security notes

- Room codes, tokens and recovery codes come from `secrets`; only keyed hashes are stored. The
  DM PIN is Argon2id. Nothing secret is logged or returned twice.
- Every protected route resolves the guest, then checks room membership and role. An entity
  of another room is a 404.
- Rate limits: room creation and joins, PIN and recovery attempts, dice rolls, chat.
- A guest token is a bearer credential: keep it in memory or `sessionStorage`, send it only
  over HTTPS, and offer the recovery code once at creation.

## Known limits

- Private realtime channels are published by the backend, but clients cannot subscribe to them
  directly until guests get Realtime-capable JWTs (see `scripts/supabase_rls.sql`). Until then
  clients fetch private data over HTTP (`messages`, `events`) after any notification.
- One Uvicorn worker (in-memory rate limits). Scale-out needs a shared limiter.
- Map and token art are paths under `/assets/...` that the frontend must host.
