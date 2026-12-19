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

## characters (task 003)
| Method | Path | Notes |
|---|---|---|
| POST | `rooms/{id}/characters` | 201. Players only, one each (409). Body `{name, species (Human/Elf/Dwarf/Halfling), character_class (Warrior/Mage/Rogue/Cleric), background?, appearance?}` (case-insensitive). Stats, HP, armor, abilities, equipment are generated; sending them is a 422 |
| GET | `rooms/{id}/characters` | all characters in the room |
| GET | `characters/{id}` | 404 if the character is in another room |
| PATCH | `characters/{id}` | `name`, `background`, `appearance` only; owner or DM. HP has its own endpoints |

Stat rules: standard array (15, 14, 13, 12, 10, 8) assigned by class priority, plus species
bonuses worth +2 in total. HP = class base (12/10/8/6) + CON modifier; armor = class base
(+ DEX modifier for Mage and Rogue).

## dice (task 003)
| Method | Path | Notes |
|---|---|---|
| POST | `rooms/{id}/dice/roll` | 201. `{expression, purpose?, character_id?, advantage?, disadvantage?}`. Grammar `[N]dS[+/-M...]`, S in 4/6/8/10/12/20, N ≤ 20, |M| ≤ 100. Advantage and disadvantage only for a single d20 (both set cancel out). Purposes: attack, damage, initiative, ability_check, check, custom. Rolling for a character needs ownership (DM may roll for any). 30 rolls/min per guest. Event `dice.rolled` |
| GET | `rooms/{id}/dice/history` | newest first; `limit` (≤ 100), `offset` |

`result`: `{expression, count, sides, modifier, mode, dice[], discarded[], total}`.

## campaign and maps (task 004)
| Method | Path | Notes |
|---|---|---|
| POST | `rooms/{id}/start-adventure` | 201, DM only. Needs ≥ 1 character and a `lobby` room (409 otherwise). Creates the campaign, the five maps and their tokens, puts a token per character on the first map, room → `active` |
| GET | `rooms/{id}/campaign` | `{id, adventure_id, current_map_id, story_state, campaign_state, ...}`; 404 before the start |
| GET | `campaigns/{id}/maps` | `[{id, name, map_type, is_active, key, order}]`; players only see maps reached so far |
| GET | `maps/{id}` | `{..., revealed: [[x, y]], tokens}`. Players get tokens that are visible **and** in a revealed cell; enemy tokens show `metadata: {status: healthy/bloodied/defeated}`, the DM sees full stats. Unreached maps are 404 for players |
| POST | `maps/{id}/activate` | DM: make this the current scene (marks it reached, adds missing player tokens). 409 while combat runs. Events `map.changed`, `campaign.updated` |
| POST | `maps/{id}/reveal` | DM. Exactly one of `cells: [[x, y]...]` (≤ 500) or `rect {x, y, width, height}`; `hide: true` re-fogs them. Event `map.revealed` |
| POST | `maps/{id}/tokens` | 201, DM. `{token_type, name, grid_x, grid_y, visible_to_players?, character_id?, asset_url?, stats?}`; `stats {max_hp, armor, attack_bonus, damage, range?, initiative_bonus?}` required for enemies only |
| PATCH | `map-tokens/{id}/position` | `{grid_x, grid_y}`. DM: any token. Player: own token only, room `active`, active exploration map, no combat, ≤ 8 cells per move, revealed and unoccupied target. Otherwise 403/409/422. Event `token.moved` (DM-only audience if players cannot see the token) |
| PATCH | `map-tokens/{id}/visibility` | DM `{visible_to_players}`. Event `token.visibility_changed` |

Maps and tokens use grid coordinates from the top-left (0, 0). Map art and token art are paths
under `/assets/...` that the frontend hosts. Snapshot (`reconnect`) now also carries
`characters`, `campaign` and `current_map` (as the caller may see it).

## combat (task 005)
| Method | Path | Notes |
|---|---|---|
| POST | `rooms/{id}/combat/start` | 201, DM. Current map must be tactical, room `active`, no running combat. Every standing player token and undefeated enemy token joins; initiative = 1d20 + modifier (DEX for players, `initiative_bonus` for enemies), stored as dice rolls. Ties: higher modifier, then name. Events `combat.started`, `combat.turn_changed` |
| GET | `rooms/{id}/combat/current` | `CombatOut`; 404 when none. Players do not see enemy HP (a `status` label instead) nor hidden enemies |
| POST | `combat/{id}/actions/attack` | `{target_token_id, override?: {hit?, damage?}}`. Active combatant only (DM may act for anyone; `override` is DM-only → 403). Range, side and target checks → 422. Attack = 1d20 + ability modifier + 2 vs armor (+2 if the target defends); natural 20 is a critical hit (damage dice doubled), natural 1 misses. Result `{action, outcome (hit/crit/miss), natural, attack_total, damage, attack_roll_id, damage_roll_id, target_status, overridden}`. One action per turn (409) |
| POST | `combat/{id}/actions/move` | `{grid_x, grid_y}`; 6 cells per turn (diagonals cost 1), cells must be free. 422 / 409 |
| POST | `combat/{id}/actions/defend` | uses the action; +2 armor until the defender's next turn |
| POST | `combat/{id}/actions/end-turn` | advances to the next standing combatant; a wrap increments `round_number`. Defeated enemies and players at 0 HP are skipped |
| POST | `combat/{id}/end` | DM. Outcome `ended_by_dm`. Combat also ends by itself: `victory` (no enemies left) or `defeat` (no players standing) |

Responses of actions: `{combat: CombatOut, result}`. Players act only when the active
combatant is their own character and the room is `active` (403 otherwise). Events:
`combat.action` (DM-only audience if a hidden token is involved), `token.moved`,
`character.hp_changed`, `combat.ended`.

## HP and DM controls (task 005)
| Method | Path | Notes |
|---|---|---|
| POST | `characters/{id}/damage` | DM. `{amount 1..999}`; HP floors at 0 |
| POST | `characters/{id}/heal` | DM. HP caps at max |
| PATCH | `characters/{id}/hp` | DM. `{current_hp?, max_hp?}`; `current_hp > max_hp` → 422 |
| POST | `rooms/{id}/pause` / `resume` | DM. `active ⇄ paused`; paused blocks player moves and combat actions (409). Event `room.paused` / `room.resumed` |
| POST | `rooms/{id}/end-session` | DM. Closes any combat, room and campaign → `completed`; everything is read-only afterwards |

All HP changes emit the durable `character.hp_changed` `{before, after, max_hp, reason}`.

## chat and events (task 006)
| Method | Path | Notes |
|---|---|---|
| GET | `rooms/{id}/messages` | Messages the caller may read, oldest first; `limit` (≤ 100), `before` (timestamp). Shared ones; `dm_only` ones the caller sent (the DM reads all); `private` ones the caller sent or received. The DM does not read private player chat |
| POST | `rooms/{id}/messages` | 201. `{content (1-2000), message_type?: chat/narration/announcement, visibility?: shared/dm_only}`. Narration and announcements are DM-only and shared; `system` is server-written; `private` → 422. 30 per minute per guest |
| POST | `rooms/{id}/messages/private` | 201. `{recipient_id, content}`; recipient must be in the room and not yourself |
| GET | `rooms/{id}/events` | Durable events with `sequence > after` (default 0), oldest first, `limit` ≤ 500. Same shape as the realtime envelope. DM-only events are left out for players |

The server also writes narration (adventure start, scene changes) and system notices (combat
start/end) as shared messages.

## realtime contract
Channel `room:{room_id}` (shared); `room:{room_id}:dm` and `room:{room_id}:p:{participant_id}`
are broadcast with `private: true` for DM-only and one-recipient events. Envelope:
`{event_id, event_type, room_id, actor_id, sequence, timestamp, payload}`; `sequence` is a
per-room counter, so gaps are normal (ephemeral events consume numbers without being stored).

Events: `participant.joined/left/presence`, `character.created/updated/hp_changed`,
`campaign.updated`, `map.changed/revealed`, `token.added/moved/visibility_changed`,
`dice.rolled`, `combat.started/turn_changed/action/ended`, `chat.message`, `room.paused/resumed/
completed/archived`. Durable (stored, served by `/events`): everything except `participant.*`,
`dice.rolled` and `chat.message`.

Clients must ignore duplicate `event_id`s and, after a reconnect, call `reconnect` for the
snapshot and `events?after=<last_sequence>` for anything durable they missed.
