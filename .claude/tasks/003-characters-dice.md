# 003 Characters and dice

## Decisions
- Deterministic, balanced generation (standard array) instead of random stats: fair for four
  guests and trivially testable. All species/class combinations sum to the same total.
- One character per player; DM has none. Leaving keeps the character.
- Dice parsed by a regex grammar, no `eval`; `secrets.SystemRandom`. `record_roll` is the only
  place rolls are created, so combat rolls are stored and announced too.
- `dice.rolled` is ephemeral (no `game_events` row); the `dice_rolls` table is the history.

## Checklist
- [x] rules, schemas, repositories, services, endpoints, tests (parser fuzz cases, advantage,
  persistence, ownership, rate limit, balance)

## Handover
**API.** api-spec "characters", "dice". **Database.** none. **Frontend.** Send only identity
fields when creating a character; read numbers from the response. **Tests.** 61 total.
**Future.** Level-ups, inventory (out of MVP).
