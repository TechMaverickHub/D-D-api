from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.dice_roll import DiceRoll


async def history(
    session: AsyncSession, room_id: UUID, *, limit: int, offset: int
) -> list[DiceRoll]:
    stmt = (
        select(DiceRoll)
        .where(DiceRoll.room_id == room_id)
        .order_by(DiceRoll.created_at.desc(), DiceRoll.id)
        .limit(limit)
        .offset(offset)
    )
    return list((await session.execute(stmt)).scalars())
