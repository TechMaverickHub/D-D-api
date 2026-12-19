from uuid import UUID

from fastapi import APIRouter

from app.api.deps import Me, Uow
from app.schemas.character import CharacterOut
from app.schemas.combat import HpAmount, HpSet
from app.schemas.room import RoomOut
from app.services import dm_service, hp_service, room_service

router = APIRouter(tags=["dm controls"])


@router.post("/rooms/{room_id}/pause", response_model=RoomOut, summary="DM pauses the session")
async def pause(room_id: UUID, me: Me, uow: Uow):
    out = room_service.room_out(await dm_service.pause(uow, me, room_id))
    await uow.commit()
    return out


@router.post("/rooms/{room_id}/resume", response_model=RoomOut, summary="DM resumes the session")
async def resume(room_id: UUID, me: Me, uow: Uow):
    out = room_service.room_out(await dm_service.resume(uow, me, room_id))
    await uow.commit()
    return out


@router.post(
    "/rooms/{room_id}/end-session",
    response_model=RoomOut,
    summary="DM ends the session; the campaign is completed",
)
async def end_session(room_id: UUID, me: Me, uow: Uow):
    out = room_service.room_out(await dm_service.end_session(uow, me, room_id))
    await uow.commit()
    return out


@router.post(
    "/characters/{character_id}/damage",
    response_model=CharacterOut,
    summary="DM deals damage (HP never drops below 0)",
)
async def damage(character_id: UUID, body: HpAmount, me: Me, uow: Uow):
    out = CharacterOut.model_validate(await hp_service.damage(uow, me, character_id, body.amount))
    await uow.commit()
    return out


@router.post(
    "/characters/{character_id}/heal",
    response_model=CharacterOut,
    summary="DM heals (HP never exceeds the maximum)",
)
async def heal(character_id: UUID, body: HpAmount, me: Me, uow: Uow):
    out = CharacterOut.model_validate(await hp_service.heal(uow, me, character_id, body.amount))
    await uow.commit()
    return out


@router.patch(
    "/characters/{character_id}/hp",
    response_model=CharacterOut,
    summary="DM sets current and/or maximum HP",
)
async def set_hp(character_id: UUID, body: HpSet, me: Me, uow: Uow):
    out = CharacterOut.model_validate(
        await hp_service.adjust(uow, me, character_id, body.current_hp, body.max_hp)
    )
    await uow.commit()
    return out
