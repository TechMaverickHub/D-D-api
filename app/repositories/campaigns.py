from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.campaign import Campaign
from app.models.map import GameMap, MapToken


async def get_by_room(session: AsyncSession, room_id: UUID) -> Campaign | None:
    return (
        await session.execute(select(Campaign).where(Campaign.room_id == room_id))
    ).scalar_one_or_none()


async def get(session: AsyncSession, campaign_id: UUID) -> Campaign | None:
    return await session.get(Campaign, campaign_id)


async def list_maps(session: AsyncSession, campaign_id: UUID) -> list[GameMap]:
    stmt = select(GameMap).where(GameMap.campaign_id == campaign_id)
    maps = list((await session.execute(stmt)).scalars())
    return sorted(maps, key=lambda m: m.map_metadata.get("order", 0))


async def get_map(session: AsyncSession, map_id: UUID) -> GameMap | None:
    return await session.get(GameMap, map_id)


async def deactivate_maps(session: AsyncSession, campaign_id: UUID) -> None:
    await session.execute(
        update(GameMap)
        .where(GameMap.campaign_id == campaign_id)
        .values(is_active=False)
        .execution_options(synchronize_session="fetch")
    )


async def get_token(
    session: AsyncSession, token_id: UUID, *, lock: bool = False
) -> MapToken | None:
    stmt = select(MapToken).where(MapToken.id == token_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def list_tokens(session: AsyncSession, map_id: UUID) -> list[MapToken]:
    stmt = select(MapToken).where(MapToken.map_id == map_id).order_by(MapToken.name, MapToken.id)
    return list((await session.execute(stmt)).scalars())
