from uuid import UUID

from fastapi import APIRouter, status

from app.api.deps import Me, Uow
from app.schemas.combat import ActionOut, AttackRequest, CombatOut, MoveRequest
from app.services import combat_service as svc

router = APIRouter(tags=["combat"])


@router.post(
    "/rooms/{room_id}/combat/start",
    response_model=CombatOut,
    status_code=status.HTTP_201_CREATED,
    summary="DM starts an encounter on the current tactical map; initiative is rolled",
)
async def start(room_id: UUID, me: Me, uow: Uow):
    out = await svc.start(uow, me, room_id)
    await uow.commit()
    return out


@router.get(
    "/rooms/{room_id}/combat/current",
    response_model=CombatOut,
    summary="The running combat (404 when none)",
)
async def current(room_id: UUID, me: Me, uow: Uow):
    return await svc.current(uow, me, room_id)


@router.post(
    "/combat/{combat_id}/actions/attack",
    response_model=ActionOut,
    summary="Attack a target; the server rolls attack and damage",
)
async def attack(combat_id: UUID, body: AttackRequest, me: Me, uow: Uow):
    out = await svc.attack(uow, me, combat_id, body)
    await uow.commit()
    return out


@router.post(
    "/combat/{combat_id}/actions/move",
    response_model=ActionOut,
    summary="Move the active combatant (6 cells per turn)",
)
async def move(combat_id: UUID, body: MoveRequest, me: Me, uow: Uow):
    out = await svc.move(uow, me, combat_id, body)
    await uow.commit()
    return out


@router.post(
    "/combat/{combat_id}/actions/defend",
    response_model=ActionOut,
    summary="Defend: +2 armor until your next turn",
)
async def defend(combat_id: UUID, me: Me, uow: Uow):
    out = await svc.defend(uow, me, combat_id)
    await uow.commit()
    return out


@router.post(
    "/combat/{combat_id}/actions/end-turn",
    response_model=ActionOut,
    summary="End the active combatant's turn",
)
async def end_turn(combat_id: UUID, me: Me, uow: Uow):
    out = await svc.end_turn(uow, me, combat_id)
    await uow.commit()
    return out


@router.post("/combat/{combat_id}/end", response_model=CombatOut, summary="DM ends the combat")
async def end(combat_id: UUID, me: Me, uow: Uow):
    out = await svc.end(uow, me, combat_id)
    await uow.commit()
    return out
