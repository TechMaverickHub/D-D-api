# Database

PostgreSQL in production (Supabase), SQLite in unit tests. Models in `app/models`, revisions in
`alembic/versions`. UUID primary keys, UTC timestamps (`UTCDateTime`), enums as VARCHAR + CHECK,
JSONB (JSON on SQLite) for flexible payloads.

| Table | Notes |
|---|---|
| rooms | `room_code` unique; `host_pin_hash` Argon2id; `dm_participant_id` (no FK); `event_seq` per-room event counter |
| participants | `session_token_hash` unique, `recovery_code_hash`, `left_at`; partial unique index: one DM per room |
| characters | one per participant; CHECK `0 <= current_hp <= max_hp`; stats/abilities/equipment JSON |
| campaigns | one per room; `current_map_id` (no FK), `story_state`, `campaign_state` |
| maps | `metadata`: `{key, order, revealed: [[x, y]]}`; one active per campaign (service-enforced) |
| map_tokens | position, `visible_to_players`; enemy stats in `metadata` |
| combats | partial unique index: one `active` combat per campaign; `turn_state` JSON |
| dice_rolls | `result` JSON: dice, modifier, total, mode |
| chat_messages | `visibility` shared/dm_only/private, `recipient_id` |
| game_events | durable events; unique `(room_id, sequence)`; `dm_only` hides DM events from players |

Every table is protected from direct client access by `scripts/supabase_rls.sql` (RLS on, no
policies): the backend connects with a database role and clients never query tables.
