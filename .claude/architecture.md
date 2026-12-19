# Architecture

| Concern | Choice |
|---|---|
| Language / web | Python 3.12, FastAPI, Pydantic v2, Uvicorn |
| Database | PostgreSQL (Supabase) via SQLAlchemy 2 async + asyncpg; SQLite (aiosqlite) in tests |
| Migrations | Alembic, async env, `render_as_batch=True` |
| Auth | Opaque guest bearer tokens (HMAC-SHA256 hashed); DM PIN Argon2id |
| Realtime | Supabase Realtime Broadcast, server side via its REST endpoint (httpx) |
| Tests / lint | pytest + pytest-asyncio, ruff |
| Hosting | Render (Docker), Supabase for Postgres and Realtime |

```
API (app/api/v1/endpoints) -> Auth deps -> Services -> Repositories -> PostgreSQL
                                              |
                                  Rules (pure) and UnitOfWork (events)
```

## Unit of work and events

`UnitOfWork` (`app/db/uow.py`) wraps the request's session. `uow.emit(...)` allocates the next
per-room sequence (an atomic `UPDATE rooms SET event_seq = event_seq + 1 RETURNING`), stores a
`game_events` row when the event is durable, and queues the envelope. `uow.commit()` commits and
then publishes; a publish failure is logged and ignored, since clients refetch state.

Audiences: `room` (`room:{id}`), `dm` (`room:{id}:dm`, `private: true`) and `participants`
(`room:{id}:p:{participant_id}`, private chat). Durable events are `room` or `dm` only; `dm`
events are filtered out of the events endpoint for players.

## Identity

`POST /rooms` and `POST /rooms/join` return a token and a one-time recovery code. Only
`HMAC(APP_SECRET_KEY, value)` is stored. `Authorization: Bearer <token>` resolves to the
participant; a left participant's token stops working. `verify-host` (PIN) and `reconnect`
(recovery code) issue a replacement token and invalidate the old one.

## Game rules

- Stats: standard array assigned by class priority plus species bonuses; HP and armor from class
  tables (`app/rules/character_rules.py`).
- Dice: restricted parser `NdS(+|-)M...`, `secrets.SystemRandom`, advantage/disadvantage on a
  single d20 (`app/rules/dice_rules.py`).
- Combat: initiative = 1d20 + DEX modifier; attack = 1d20 + modifier vs armor (natural 20 hits and
  doubles dice, natural 1 misses); movement 6 cells per turn (diagonals count 1); defend gives
  +2 armor until the combatant's next turn (`app/rules/combat_rules.py`).
- Enemy stats live in the enemy token's metadata; enemy HP is hidden from players.

## Reliability and limits

- Rate limits are in memory (sliding window) and assume one Uvicorn worker, which also matches
  the Render free tier. Move them to the database or Redis before scaling out.
- Render's free tier sleeps after about 15 idle minutes (cold start of tens of seconds) and
  Supabase's free tier pauses idle projects; see README.
