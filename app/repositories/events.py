from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.game_event import GameEvent


async def after(
    session: AsyncSession, room_id: UUID, sequence: int, *, include_dm_only: bool, limit: int
) -> list[GameEvent]:
    stmt = select(GameEvent).where(GameEvent.room_id == room_id, GameEvent.sequence > sequence)
    if not include_dm_only:
        stmt = stmt.where(GameEvent.dm_only.is_(False))
    stmt = stmt.order_by(GameEvent.sequence).limit(limit)
    return list((await session.execute(stmt)).scalars())
