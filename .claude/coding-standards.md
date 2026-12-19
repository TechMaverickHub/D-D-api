# Coding Standards

- **Layers.** Route (`app/api/v1/endpoints`): validate, resolve dependencies, call one service,
  `await uow.commit()`. Service (`app/services`): rules, authorization, orchestration, events.
  Repository (`app/repositories`): SQLAlchemy queries only; may `flush`, never `commit`.
  Rules (`app/rules`): pure functions (dice, stats, combat maths); no database.
- **Transactions.** One `UnitOfWork` per request. `uow.commit()` commits, then publishes the
  queued events. An exception rolls everything back and nothing is published.
- **Locks.** Combat and HP changes `SELECT ... FOR UPDATE` the rows they change.
- **Errors.** Raise `AppError` subclasses; no bare `except`. `except Exception` only where a
  failure must not break the request (event publishing), with a log line.
- **Schemas.** Request models use `extra="forbid"` and explicit length limits.
- **Authorization.** `Me` (the guest) plus `require_member` / `require_dm` from
  `app/core/permissions.py`. An entity from another room is a 404, not a 403.
- **Secrets.** Never log or return tokens, PINs, recovery codes or hashes.
- **Style.** PEP 8 via ruff (line length 100), type hints, comments explain why.
- **Tests.** By risk: permissions, turn enforcement, HP bounds, dice validation, private
  messages, reconnect. No live network; Supabase is a fake publisher.
