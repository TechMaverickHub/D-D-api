import os
from collections.abc import AsyncIterator

import pytest
import sqlalchemy as sa
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.base import Base
from app.db.session import make_session_factory
from app.main import create_app
from app.realtime.events import Envelope

import app.models  # noqa: F401  isort:skip


class FakePublisher:
    def __init__(self) -> None:
        self.events: list[Envelope] = []
        self.fail = False

    async def publish(self, envelope: Envelope) -> None:
        if self.fail:
            raise RuntimeError("realtime down")
        self.events.append(envelope)

    async def aclose(self) -> None:
        return None

    def of_type(self, event_type: str) -> list[Envelope]:
        return [e for e in self.events if e.event_type == event_type]


def make_settings(**overrides) -> Settings:
    values = dict(
        app_secret_key="test-secret-key-0123456789-abcdefghijkl",
        database_url="sqlite+aiosqlite://",
        argon2_time_cost=1,
        argon2_memory_kib=8,
        frontend_origin="http://localhost:5173",
        rate_join_limit=1000,
        rate_pin_limit=1000,
        rate_dice_limit=1000,
        rate_chat_limit=1000,
    )
    values.update(overrides)
    return Settings(_env_file=None, **values)


@pytest.fixture
async def engine() -> AsyncIterator:
    url = os.environ.get("TEST_DATABASE_URL")
    if url:  # a real PostgreSQL server, as in the spec
        eng = create_async_engine(
            Settings(_env_file=None, app_secret_key="x" * 40, database_url=url).database_url
        )
    else:
        eng = create_async_engine(
            "sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
        )

        @sa.event.listens_for(eng.sync_engine, "connect")
        def _fk(conn, _):  # noqa: ANN001
            conn.execute("PRAGMA foreign_keys=ON")

    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


@pytest.fixture
def publisher() -> FakePublisher:
    return FakePublisher()


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def app(engine, publisher, settings):
    return create_app(settings, session_factory=make_session_factory(engine), publisher=publisher)


@pytest.fixture
async def client(app) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/v1") as c:
        yield c


class ScriptedRng:
    """Dice source for tests: pops scripted values, otherwise returns `default`."""

    def __init__(self) -> None:
        self.queue: list[int] = []
        self.default = 10

    def randint(self, a: int, b: int) -> int:
        value = self.queue.pop(0) if self.queue else self.default
        return max(a, min(b, value))


@pytest.fixture
def rng(monkeypatch) -> ScriptedRng:
    from app.rules import dice_rules

    source = ScriptedRng()
    monkeypatch.setattr(dice_rules, "_RNG", source)
    return source
