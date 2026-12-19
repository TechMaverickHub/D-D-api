# Plan & Implement Workflow

Plan in a task file, then implement straight away; no approval step.

1. Write `.claude/tasks/NNN-name.md`: goal, scope, assumptions, decisions, files, steps, risks,
   future improvements, checklist.
2. Implement one phase at a time; write tests with it and run them with ruff.
3. Fill in the task's handover (summary, architecture notes, database changes, API changes,
   frontend changes, test results, future work) and update [tasks.md](tasks.md).
4. Update [api-spec.md](api-spec.md) and [database.md](database.md) in the same task.
5. Commit after each phase: `feat:`/`fix:`/`docs:`/`test:` prefix, imperative summary.

Read first: PROJECT.md, architecture.md, api-spec.md, database.md, plan.md, tasks.md,
coding-standards.md.

## Never

- Placeholder implementations or TODO comments; hardcoded secrets.
- Trusting a client for rolls, stats, HP, turn ownership or role.
- Evaluating dice expressions with `eval`.
- Logging tokens, PINs or recovery codes; returning hashes.
- Putting DM-only data in shared event payloads.
- Refactoring unrelated code.

## Commands

- Install: `uv sync`
- Run: `uv run uvicorn app.main:create_app --factory --reload`
- Migrate: `uv run alembic upgrade head`; new revision: `uv run alembic revision --autogenerate -m "..."`
- Test: `uv run pytest -q` (SQLite in memory); PostgreSQL: set `TEST_DATABASE_URL`
- Lint: `uv run ruff check .` and `uv run ruff format --check .`
