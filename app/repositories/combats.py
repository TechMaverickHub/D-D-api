from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import CombatStatus
from app.models.combat import Combat


async def get(session: AsyncSession, combat_id: UUID, *, lock: bool = False) -> Combat | None:
    stmt = select(Combat).where(Combat.id == combat_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def get_active(
    session: AsyncSession, campaign_id: UUID, *, lock: bool = False
) -> Combat | None:
    stmt = select(Combat).where(
        Combat.campaign_id == campaign_id, Combat.status == CombatStatus.ACTIVE
    )
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()
