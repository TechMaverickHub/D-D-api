from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.deps import Me, Uow, limit_by_participant
from app.schemas.dice import DiceRollOut, DiceRollRequest
from app.services import dice_service as svc

router = APIRouter(prefix="/rooms/{room_id}/dice", tags=["dice"])


@router.post(
    "/roll",
    status_code=status.HTTP_201_CREATED,
    response_model=DiceRollOut,
    dependencies=[limit_by_participant("dice", "rate_dice_limit")],
    summary="Roll dice; the server rolls and stores the result",
)
async def roll(room_id: UUID, body: DiceRollRequest, me: Me, uow: Uow):
    out = DiceRollOut.model_validate(await svc.roll_dice(uow, me, room_id, body))
    await uow.commit()
    return out


@router.get("/history", response_model=list[DiceRollOut], summary="Recent rolls, newest first")
async def history(
    room_id: UUID,
    me: Me,
    uow: Uow,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return await svc.history(uow, me, room_id, limit=limit, offset=offset)
