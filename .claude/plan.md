# Plan

Smallest reliable implementation of the MVP, built in phases; each phase is a task file, tests
and one commit.

```
001 Foundation, models, migration, health
002 Rooms and guest sessions (PIN, tokens, reconnect, leave, archive)
003 Characters and dice
004 Campaign, maps, tokens, fog, starter adventure
005 Combat, HP and DM controls
006 Chat, realtime events, event recovery
007 Deployment files, README, final pass
```

## Definition of done (from the spec)

1. DM creates a persistent room. 2. Four players join by code. 3. Everyone can reconnect.
4. Characters can be created and read. 5. DM starts the adventure and reveals maps.
6. Players move tokens according to mode. 7. Dice are server-generated and stored.
8. Initiative and turn order work. 9. Attacks, damage, healing, HP work.
10. Chat and events reach the right people. 11. DM-only actions are refused to players.
12. A restarted backend restores a campaign from PostgreSQL.

## Out of scope

Microservices, an adventure editor, inventory systems, dynamic lighting, Supabase guest JWTs for
client-side Realtime authorization (see 007 future work).
