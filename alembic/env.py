"""Async Alembic environment; the URL comes from the app settings (DATABASE_URL)."""

import asyncio

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

import app.models  # noqa: F401  (registers tables)
from alembic import context
from app.core.config import get_settings
from app.db.base import Base, UTCDateTime

target_metadata = Base.metadata


def render_item(type_: str, obj, autogen_context):  # noqa: ANN001
    """Keep migrations free of app imports: render custom types as plain SQLAlchemy ones."""
    if type_ == "type":
        if isinstance(obj, UTCDateTime):
            autogen_context.imports.add("import sqlalchemy as sa")
            return "sa.DateTime(timezone=True)"
        if isinstance(obj, sa.JSON):
            autogen_context.imports.add("import sqlalchemy as sa")
            autogen_context.imports.add("from sqlalchemy.dialects import postgresql")
            return 'sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")'
    return False


def _configure(connection) -> None:  # noqa: ANN001
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=True,  # SQLite cannot ALTER most things
        render_item=render_item,
        compare_type=False,  # the custom types above compare unequal to their plain renderings
    )


def _run_sync(connection) -> None:  # noqa: ANN001
    _configure(connection)
    with context.begin_transaction():
        context.run_migrations()


async def run_online() -> None:
    engine = create_async_engine(get_settings().database_url)
    async with engine.connect() as connection:
        await connection.run_sync(_run_sync)
    await engine.dispose()


if context.is_offline_mode():
    context.configure(
        url=get_settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(run_online())
