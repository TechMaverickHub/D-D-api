# 004 Campaign, maps, adventure

## Decisions
- Adventure is Python data (`app/adventures/whispering_woods.py`): village (exploration), forest
  path, sunken ruins, heart chamber (tactical), dawn epilogue. All maps are created at start;
  only the first is `discovered`, so players cannot read ahead.
- Fog is a set of revealed cells in `maps.metadata.revealed`; no lighting engine.
- Enemy stats live in the enemy token's metadata; players see a health label only.
- Movement outside combat: exploration maps only, 8 cells per move, revealed and unoccupied
  target. Tactical movement is a combat action (task 005).
- Hidden tokens' events go to the DM audience, so concealed enemies never leak.
- Added `POST /maps/{id}/activate` (the spec has no way to change scene) and a `token.added`,
  `token.visibility_changed` event.
- Snapshot assembly lives in `snapshot_service` to avoid a cycle between room and map services.

## Checklist
- [x] data, rules, schemas, services, endpoints, tests (start rules, gating, fog, moves, hidden
  events, restart recovery)

## Handover
**API.** api-spec "campaign and maps". **Database.** none. **Frontend.** Host `/assets/maps/*`
and `/assets/tokens/*`; refetch `GET /maps/{id}` after `map.revealed`. **Tests.** 77 total.
**Future.** Per-token line of sight, multiple adventures.
