# 005 Combat, HP, DM controls

## Decisions
- Combat state: ordered `initiative_order` JSON (token id, kind, modifier, initiative, defending)
  plus `turn_state` (movement used, action used, final outcome). The row is locked for every
  action; a partial unique index allows one active combat per campaign.
- Enemies are DM-driven: the DM submits their moves and attacks (and may act for players).
  `override {hit, damage}` lets the DM decide an outcome.
- `hp_service.set_hp` is the only writer of `characters.current_hp` (clamped to 0..max).
- Enemy HP lives in token metadata; players see a label; broadcast views are always built with
  `dm=False`.
- Hidden tokens: any action involving one is announced to the DM audience only.
- Actions beyond the spec's list: `defend` is included as the spec asks ("move, attack, defend
  and end turn").
- RNG is the module-level `dice_rules._RNG`; tests substitute a scripted source.

## Checklist
- [x] rules, schemas, hp/dm/combat services, endpoints
- [x] tests: initiative order and ties, turn enforcement, hit/miss/crit, range, side, override,
  defend, move budget, round wrap, downed skip, victory/defeat, HP bounds, pause/resume, end

## Handover
**API.** api-spec "combat", "HP and DM controls". **Database.** none.
**Frontend.** After each action, apply the `combat` object in the response; other clients get
`combat.action` / `combat.turn_changed`. Show enemy `status`, never expect enemy HP.
**Tests.** 101 total. **Future.** Conditions, spell effects, opportunity attacks.
