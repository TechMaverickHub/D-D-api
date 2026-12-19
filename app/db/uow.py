"""Unit of work: one transaction per request plus the events to publish once it commits."""

import logging
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow
from app.models.game_event import GameEvent
from app.realtime.events import Audience, Envelope
from app.realtime.publisher import Publisher
from app.repositories import rooms as rooms_repo

logger = logging.getLogger(__name__)


class UnitOfWork:
    def __init__(self, session: AsyncSession, publisher: Publisher) -> None:
        self.session = session
        self._publisher = publisher
        self._pending: list[Envelope] = []

    async def emit(
        self,
        room_id: UUID,
        actor_id: UUID | None,
        event_type: str,
        payload: dict[str, Any],
        *,
        durable: bool = True,
        audience: Audience = "room",
        recipients: tuple[UUID, ...] = (),
    ) -> Envelope:
        """Number the event, optionally persist it, and queue it for publication.

        Durable events are the ones needed for recovery and audit; chat and dice have their own
        tables, so they pass `durable=False`. Participant-addressed events are never durable.
        """
        sequence = await rooms_repo.next_sequence(self.session, room_id)
        now: datetime = utcnow()
        envelope = Envelope(
            uuid4(), event_type, room_id, actor_id, sequence, now, payload, audience, recipients
        )
        if durable:
            self.session.add(
                GameEvent(
                    id=envelope.event_id,
                    room_id=room_id,
                    actor_id=actor_id,
                    event_type=event_type,
                    payload=payload,
                    sequence=sequence,
                    dm_only=audience == "dm",
                    created_at=now,
                )
            )
        self._pending.append(envelope)
        return envelope

    async def commit(self) -> None:
        """Persist first, publish second; a publish failure never undoes the action."""
        await self.session.commit()
        pending, self._pending = self._pending, []
        for envelope in pending:
            try:
                await self._publisher.publish(envelope)
            except Exception as exc:  # noqa: BLE001 - clients recover through the events endpoint
                logger.warning("realtime publish failed: %s", type(exc).__name__)
