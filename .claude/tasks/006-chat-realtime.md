# 006 Chat, realtime, event recovery

## Decisions
- Visibility is computed in the repository query, so a message a viewer may not read is never
  loaded. Private events are addressed to participant topics; the room topic never carries them.
- Server-written narration and system notices use the DM's participant id (the FK is required).
- Ephemeral events (chat, dice, presence) are not stored; they still take a sequence number.
- `GET /rooms/{id}/events` is an addition to the spec: it makes "fetch current state after a
  missed publish" concrete for durable events.
- Supabase publisher posts to `/realtime/v1/api/broadcast` with the service-role key (server
  only). Failures are logged without details and never fail the request.

## Checklist
- [x] chat repo/service/endpoints, events endpoint, narration and system hooks
- [x] tests: visibility matrix, private never on the room topic, validation, pagination, rate
  limit, event ordering/deduplication, DM-only events filtered, Supabase request shape

## Handover
**API.** api-spec "chat and events", "realtime contract". **Database.** none.
**Frontend.** Subscribe to `room:{id}`; the DM also to `room:{id}:dm`; every guest to
`room:{id}:p:{their participant id}`. **Tests.** 116 total.
**Future.** Guest JWTs so private channels can be authorised by Supabase RLS (see 007).
