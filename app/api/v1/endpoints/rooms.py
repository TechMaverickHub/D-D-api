from uuid import UUID

from fastapi import APIRouter, Request, status

from app.api.deps import AppSettings, MaybeMe, Me, Uow, client_ip, limit_by_ip
from app.schemas.room import (
    ParticipantOut,
    Reconnect,
    ReconnectOut,
    RoomCreate,
    RoomJoin,
    RoomOut,
    RoomSession,
    VerifyHost,
)
from app.services import room_service as svc
from app.services import snapshot_service

router = APIRouter(prefix="/rooms", tags=["rooms"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=RoomSession,
    dependencies=[limit_by_ip("create_room", "rate_join_limit")],
    summary="Create a room; the caller becomes the DM",
)
async def create_room(body: RoomCreate, request: Request, uow: Uow, settings: AppSettings):
    room, dm, token, recovery = await svc.create_room(
        uow,
        settings,
        request.app.state.pin_hasher,
        name=body.name,
        pin=body.pin.get_secret_value(),
        display_name=body.display_name,
    )
    out = RoomSession(
        room=svc.room_out(room),
        participant=ParticipantOut.model_validate(dm),
        session_token=token,
        recovery_code=recovery,
    )
    await uow.commit()
    return out


@router.post(
    "/join",
    status_code=status.HTTP_201_CREATED,
    response_model=RoomSession,
    dependencies=[limit_by_ip("join", "rate_join_limit")],
    summary="Join a room by code as a player",
)
async def join_room(body: RoomJoin, uow: Uow, settings: AppSettings):
    room, player, token, recovery = await svc.join_room(
        uow, settings, room_code=body.room_code, display_name=body.display_name
    )
    out = RoomSession(
        room=svc.room_out(room),
        participant=ParticipantOut.model_validate(player),
        session_token=token,
        recovery_code=recovery,
    )
    await uow.commit()
    return out


@router.post(
    "/{room_id}/verify-host",
    response_model=RoomSession,
    summary="Prove the DM PIN and receive a fresh DM session token",
)
async def verify_host(
    room_id: UUID, body: VerifyHost, request: Request, uow: Uow, settings: AppSettings
):
    # Keyed by ip and room so one guesser cannot lock every room's DM out.
    request.app.state.rate_limiter.check(
        "pin",
        f"{client_ip(request)}:{room_id}",
        settings.rate_pin_limit,
        settings.rate_pin_window_seconds,
    )
    dm, token = await svc.verify_host(
        uow, settings, request.app.state.pin_hasher, room_id, body.pin.get_secret_value()
    )
    room = await svc.get_room_for(uow, dm, room_id)
    out = RoomSession(
        room=svc.room_out(room), participant=ParticipantOut.model_validate(dm), session_token=token
    )
    await uow.commit()
    return out


@router.post(
    "/{room_id}/reconnect",
    response_model=ReconnectOut,
    summary="Validate the session (or a recovery code) and return current room state",
)
async def reconnect(
    room_id: UUID,
    uow: Uow,
    settings: AppSettings,
    request: Request,
    me: MaybeMe,
    body: Reconnect | None = None,
):
    body = body or Reconnect()
    if body.recovery_code:
        request.app.state.rate_limiter.check(
            "recovery",
            client_ip(request),
            settings.rate_pin_limit,
            settings.rate_pin_window_seconds,
        )
    participant, token, room = await svc.reconnect(
        uow, settings, me, room_id, body.participant_id, body.recovery_code
    )
    out = ReconnectOut(
        participant=ParticipantOut.model_validate(participant),
        session_token=token,
        snapshot=await snapshot_service.build(uow, participant, room),
    )
    await uow.commit()
    return out


@router.get("/{room_id}", response_model=RoomOut, summary="Room details")
async def get_room(room_id: UUID, me: Me, uow: Uow):
    return svc.room_out(await svc.get_room_for(uow, me, room_id))


@router.get(
    "/{room_id}/participants",
    response_model=list[ParticipantOut],
    summary="Participants currently in the room",
)
async def participants(room_id: UUID, me: Me, uow: Uow):
    return await svc.list_participants(uow, me, room_id)


@router.post(
    "/{room_id}/leave",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Leave the room (players only); frees the slot",
)
async def leave(room_id: UUID, me: Me, uow: Uow):
    await svc.leave_room(uow, me, room_id)
    await uow.commit()


@router.post("/{room_id}/archive", response_model=RoomOut, summary="Archive the room (DM only)")
async def archive(room_id: UUID, me: Me, uow: Uow):
    out = svc.room_out(await svc.archive_room(uow, me, room_id))
    await uow.commit()
    return out
