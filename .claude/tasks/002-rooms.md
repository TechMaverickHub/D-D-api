# 002 Rooms and guest sessions

## Goal
Create/join rooms, authenticate guests, authorize DM versus player, reconnect, leave, archive.

## Decisions
- Token = 256-bit `token_urlsafe`; stored as `HMAC-SHA256(APP_SECRET_KEY, token)`. Recovery code
  likewise (shown once, never regenerated).
- `verify-host` is unauthenticated on purpose: knowing the PIN is the credential, and success
  rotates the DM token (the only way back from a lost browser).
- `reconnect` accepts either the bearer token or `(participant_id, recovery_code)`; the latter
  rotates the token so a leaked old one dies.
- Room code alphabet drops look-alike characters; codes are uppercased on join.
- Joining locks the room row (`FOR UPDATE` on Postgres) so the four-player cap holds under
  concurrent joins. Display names are unique per room (case-insensitive).
- Leaving sets `left_at` instead of deleting: characters, rolls and chat keep their foreign keys.
- Rate limits: room creation and joins per ip; PIN and recovery attempts per ip (and room).

## Checklist
- [x] schemas, service, repository, endpoints
- [x] tests: create/join/full/duplicate, leave, tokens, DM-only archive, PIN, recovery,
  hashes never returned, event after commit, publish failure, rate limit

## Handover
**API.** See api-spec "rooms". **Database.** none (baseline). **Frontend.** Store
`session_token` and show `recovery_code` once. Re-call `reconnect` after a socket drop and
replace local state with `snapshot`. **Tests.** 24 total. **Future.** Optional shared device
fingerprint; IP-based limits behind a proxy need `--proxy-headers`.
