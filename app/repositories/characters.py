from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.character import Character


async def get(session: AsyncSession, character_id: UUID, *, lock: bool = False) -> Character | None:
    stmt = select(Character).where(Character.id == character_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def get_for_participant(session: AsyncSession, participant_id: UUID) -> Character | None:
    stmt = select(Character).where(Character.participant_id == participant_id)
    return (await session.execute(stmt)).scalar_one_or_none()


async def list_for_room(session: AsyncSession, room_id: UUID) -> list[Character]:
    stmt = (
        select(Character)
        .where(Character.room_id == room_id)
        .order_by(Character.created_at, Character.id)
    )
    return list((await session.execute(stmt)).scalars())
