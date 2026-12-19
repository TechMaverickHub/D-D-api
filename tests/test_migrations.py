"""The Alembic revisions must build the same schema as the models."""

import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext

import app.models  # noqa: F401
from alembic import command
from app.db.base import Base


def test_migrations_match_models(tmp_path, monkeypatch):
    db = tmp_path / "m.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db.as_posix()}")
    monkeypatch.setenv("APP_SECRET_KEY", "k" * 40)
    from app.core.config import get_settings

    get_settings.cache_clear()
    cfg = Config("alembic.ini")
    # Alembic's env uses asyncio.run, so run it outside any running loop.
    command.upgrade(cfg, "head")

    sync_engine = sa.create_engine(f"sqlite:///{db.as_posix()}")
    with sync_engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    get_settings.cache_clear()
    assert diff == []
    command.downgrade(cfg, "base")
