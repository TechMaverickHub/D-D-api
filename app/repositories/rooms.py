"""Queries for rooms and participants."""

from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import ParticipantRole
from app.models.participant import Participant
from app.models.room import Room


async def next_sequence(session: AsyncSession, room_id: UUID) -> int:
    """Atomic per-room counter; the row lock also serialises concurrent writers of one room."""
    result = await session.execute(
        update(Room)
        .where(Room.id == room_id)
        .values(event_seq=Room.event_seq + 1)
        .returning(Room.event_seq)
        .execution_options(synchronize_session=False)
    )
    return result.scalar_one()


async def get_room(session: AsyncSession, room_id: UUID, *, lock: bool = False) -> Room | None:
    stmt = select(Room).where(Room.id == room_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def get_room_by_code(session: AsyncSession, code: str, *, lock: bool = False) -> Room | None:
    stmt = select(Room).where(Room.room_code == code)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def room_code_exists(session: AsyncSession, code: str) -> bool:
    return (await get_room_by_code(session, code)) is not None


async def get_participant(session: AsyncSession, participant_id: UUID) -> Participant | None:
    return await session.get(Participant, participant_id)


async def get_participant_by_token_hash(session: AsyncSession, digest: str) -> Participant | None:
    stmt = select(Participant).where(
        Participant.session_token_hash == digest, Participant.left_at.is_(None)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def get_dm(session: AsyncSession, room_id: UUID) -> Participant | None:
    stmt = select(Participant).where(
        Participant.room_id == room_id, Participant.role == ParticipantRole.DM
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def list_participants(session: AsyncSession, room_id: UUID) -> list[Participant]:
    stmt = (
        select(Participant)
        .where(Participant.room_id == room_id, Participant.left_at.is_(None))
        .order_by(Participant.created_at, Participant.id)
    )
    return list((await session.execute(stmt)).scalars())


async def count_players(session: AsyncSession, room_id: UUID) -> int:
    stmt = (
        select(func.count())
        .select_from(Participant)
        .where(
            Participant.room_id == room_id,
            Participant.role == ParticipantRole.PLAYER,
            Participant.left_at.is_(None),
        )
    )
    return (await session.execute(stmt)).scalar_one()
