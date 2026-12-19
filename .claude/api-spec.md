# API Spec

Base path `/api/v1`. OpenAPI at `/docs` (disabled when `DOCS_ENABLED=false`). Update this file
with every endpoint change.

**Auth.** Guests send `Authorization: Bearer <session_token>`. Public: `GET /health*`,
`POST /rooms`, `POST /rooms/join`, `POST /rooms/{id}/verify-host`, and the recovery form of
`POST /rooms/{id}/reconnect`.

**Errors.** `{"error": {"code", "message", "details": [{field, message}]}}`. Codes:
`VALIDATION_ERROR` 422, `NOT_AUTHENTICATED` 401, `FORBIDDEN` 403, `NOT_FOUND` 404,
`CONFLICT` 409, `RATE_LIMITED` 429 (with `Retry-After`), `DATABASE_UNAVAILABLE` 503,
`INTERNAL_ERROR` 500. Unknown request fields are a 422. Validation errors never echo values.

**Success.** The resource itself (no envelope). Every response has `X-Request-ID`.

## health
| Method | Path | Notes |
|---|---|---|
| GET | `health` | liveness `{status: ok}` |
| GET | `health/ready` | runs `SELECT 1`; 503 `DATABASE_UNAVAILABLE` otherwise |

## rooms (task 002)
| Method | Path | Notes |
|---|---|---|
| POST | `rooms` | 201. `{name, pin (4-32), display_name?}` → `{room, participant, session_token, recovery_code}`. Caller is the DM. The token and recovery code are shown only here |
| POST | `rooms/join` | 201. `{room_code (any case), display_name}` → same shape (player). 404 unknown code; 409 full, closed, or name taken |
| POST | `rooms/{id}/verify-host` | `{pin}` → `{room, participant, session_token}`; replaces the DM token (old one stops working). 403 wrong PIN; 5 tries / 5 min per ip and room |
| POST | `rooms/{id}/reconnect` | With the bearer token and no body: `{participant, session_token: null, snapshot}`. Body `{participant_id, recovery_code}` (no token needed): also issues a new `session_token` and invalidates the old one. 403 on bad credentials |
| GET | `rooms/{id}` | room details (members only) |
| GET | `rooms/{id}/participants` | `[{id, display_name, role, is_connected, last_seen_at}]` |
| POST | `rooms/{id}/leave` | 204; players only (DM → 409). Frees the slot and revokes the token; the character stays |
| POST | `rooms/{id}/archive` | DM only; room becomes read-only |

`snapshot` = `{room, participants, last_sequence}`; later tasks add characters, campaign, map and
combat. Room statuses: `lobby → active ⇄ paused → completed → archived`.
