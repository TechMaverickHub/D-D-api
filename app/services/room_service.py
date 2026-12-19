"""Rooms, guest sessions and room lifecycle."""

import secrets
from uuid import UUID, uuid4

from app.core.config import Settings
from app.core.exceptions import Conflict, Forbidden, NotFound
from app.core.permissions import require_dm, require_member
from app.core.security import PinHasher, hash_secret, new_secret
from app.db.base import utcnow
from app.db.enums import ParticipantRole, RoomStatus
from app.db.uow import UnitOfWork
from app.models.participant import Participant
from app.models.room import Room
from app.repositories import rooms as repo
from app.schemas.room import ParticipantOut, RoomOut

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I
JOINABLE = {RoomStatus.LOBBY, RoomStatus.ACTIVE, RoomStatus.PAUSED}


def _digest(settings: Settings, value: str) -> str:
    return hash_secret(settings.app_secret_key.get_secret_value(), value)


async def _unused_code(uow: UnitOfWork, length: int) -> str:
    for _ in range(10):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(length))
        if not await repo.room_code_exists(uow.session, code):
            return code
    raise Conflict("Could not allocate a room code, try again")


async def get_room_for(
    uow: UnitOfWork, me: Participant, room_id: UUID, *, lock: bool = False
) -> Room:
    """The room if `me` belongs to it; membership is checked before existence is revealed."""
    require_member(me, room_id)
    room = await repo.get_room(uow.session, room_id, lock=lock)
    if room is None:
        raise NotFound("Room not found")
    return room


def ensure_writable(room: Room) -> None:
    if room.status in (RoomStatus.COMPLETED, RoomStatus.ARCHIVED):
        raise Conflict(f"Room is {room.status.value}")


def ensure_playable(room: Room) -> None:
    """Gameplay by players needs an active session (not lobby, paused or finished)."""
    ensure_writable(room)
    if room.status == RoomStatus.PAUSED:
        raise Conflict("The DM has paused the session")
    if room.status != RoomStatus.ACTIVE:
        raise Conflict("The adventure has not started")


async def create_room(
    uow: UnitOfWork,
    settings: Settings,
    hasher: PinHasher,
    *,
    name: str,
    pin: str,
    display_name: str,
) -> tuple[Room, Participant, str, str]:
    room_id, dm_id = uuid4(), uuid4()
    token, recovery = new_secret(), new_secret()
    room = Room(
        id=room_id,
        room_code=await _unused_code(uow, settings.room_code_length),
        name=name,
        host_pin_hash=await hasher.hash(pin),
        dm_participant_id=dm_id,
        status=RoomStatus.LOBBY,
        max_players=settings.max_players_per_room,
        settings={},
    )
    uow.session.add(room)
    await uow.session.flush()
    dm = Participant(
        id=dm_id,
        room_id=room_id,
        display_name=display_name,
        role=ParticipantRole.DM,
        session_token_hash=_digest(settings, token),
        recovery_code_hash=_digest(settings, recovery),
        is_connected=True,
    )
    uow.session.add(dm)
    await uow.session.flush()
    return room, dm, token, recovery


async def join_room(
    uow: UnitOfWork, settings: Settings, *, room_code: str, display_name: str
) -> tuple[Room, Participant, str, str]:
    room = await repo.get_room_by_code(uow.session, room_code.upper(), lock=True)
    if room is None:
        raise NotFound("Room not found")
    if room.status not in JOINABLE:
        raise Conflict("This room is no longer accepting players")
    if await repo.count_players(uow.session, room.id) >= room.max_players:
        raise Conflict("Room is full")
    existing = await repo.list_participants(uow.session, room.id)
    if any(p.display_name.casefold() == display_name.casefold() for p in existing):
        raise Conflict("That display name is taken in this room")
    token, recovery = new_secret(), new_secret()
    player = Participant(
        room_id=room.id,
        display_name=display_name,
        role=ParticipantRole.PLAYER,
        session_token_hash=_digest(settings, token),
        recovery_code_hash=_digest(settings, recovery),
        is_connected=True,
    )
    uow.session.add(player)
    await uow.session.flush()
    await uow.emit(
        room.id,
        player.id,
        "participant.joined",
        {"participant": ParticipantOut.model_validate(player).model_dump(mode="json")},
        durable=False,
    )
    return room, player, token, recovery


async def verify_host(
    uow: UnitOfWork, settings: Settings, hasher: PinHasher, room_id: UUID, pin: str
) -> tuple[Participant, str]:
    """A correct PIN replaces the DM's session token: the way back in from a new browser."""
    room = await repo.get_room(uow.session, room_id)
    if room is None:
        raise NotFound("Room not found")
    if not await hasher.verify(room.host_pin_hash, pin):
        raise Forbidden("Invalid host PIN")
    dm = await repo.get_dm(uow.session, room_id)
    if dm is None:
        raise NotFound("Room not found")
    token = new_secret()
    dm.session_token_hash = _digest(settings, token)
    dm.is_connected, dm.last_seen_at = True, utcnow()
    return dm, token


async def list_participants(uow: UnitOfWork, me: Participant, room_id: UUID) -> list[Participant]:
    await get_room_for(uow, me, room_id)
    return await repo.list_participants(uow.session, room_id)


async def reconnect(
    uow: UnitOfWork,
    settings: Settings,
    me: Participant | None,
    room_id: UUID,
    participant_id: UUID | None,
    recovery_code: str | None,
) -> tuple[Participant, str | None, Room]:
    token: str | None = None
    if recovery_code is not None and participant_id is not None:
        participant = await repo.get_participant(uow.session, participant_id)
        valid = (
            participant is not None
            and participant.room_id == room_id
            and participant.left_at is None
            and participant.recovery_code_hash is not None
            and secrets.compare_digest(
                participant.recovery_code_hash, _digest(settings, recovery_code)
            )
        )
        if not valid:
            raise Forbidden("Invalid recovery credentials")
        token = new_secret()  # the old token, possibly stolen, stops working
        participant.session_token_hash = _digest(settings, token)
    else:
        if me is None:
            raise Forbidden("Invalid recovery credentials")
        require_member(me, room_id)
        participant = me
    room = await repo.get_room(uow.session, room_id)
    if room is None:
        raise NotFound("Room not found")
    participant.is_connected, participant.last_seen_at = True, utcnow()
    await uow.emit(
        room_id,
        participant.id,
        "participant.presence",
        {"participant_id": str(participant.id), "is_connected": True},
        durable=False,
    )
    return participant, token, room


async def leave_room(uow: UnitOfWork, me: Participant, room_id: UUID) -> None:
    require_member(me, room_id)
    if me.role == ParticipantRole.DM:
        raise Conflict("The DM cannot leave; archive the room instead")
    me.left_at, me.is_connected = utcnow(), False
    await uow.emit(
        room_id, me.id, "participant.left", {"participant_id": str(me.id)}, durable=False
    )


async def archive_room(uow: UnitOfWork, me: Participant, room_id: UUID) -> Room:
    require_dm(me, room_id)
    room = await get_room_for(uow, me, room_id, lock=True)
    room.status = RoomStatus.ARCHIVED
    await uow.emit(room_id, me.id, "room.archived", {})
    return room


def room_out(room: Room) -> RoomOut:
    return RoomOut.model_validate(room)
