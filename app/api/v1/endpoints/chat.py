from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.deps import Me, Uow, limit_by_participant
from app.schemas.chat import EventOut, MessageCreate, MessageOut, PrivateMessageCreate
from app.services import chat_service as svc

router = APIRouter(prefix="/rooms/{room_id}", tags=["chat and events"])


@router.get(
    "/messages",
    response_model=list[MessageOut],
    summary="Messages the caller may read, oldest first",
)
async def list_messages(
    room_id: UUID,
    me: Me,
    uow: Uow,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before: datetime | None = None,
):
    return await svc.list_messages(uow, me, room_id, limit=limit, before=before)


@router.post(
    "/messages",
    status_code=status.HTTP_201_CREATED,
    response_model=MessageOut,
    dependencies=[limit_by_participant("chat", "rate_chat_limit")],
    summary="Chat, or (DM) narration and announcements; `dm_only` whispers to the DM",
)
async def post_message(room_id: UUID, body: MessageCreate, me: Me, uow: Uow):
    out = MessageOut.model_validate(await svc.post_message(uow, me, room_id, body))
    await uow.commit()
    return out


@router.post(
    "/messages/private",
    status_code=status.HTTP_201_CREATED,
    response_model=MessageOut,
    dependencies=[limit_by_participant("chat", "rate_chat_limit")],
    summary="Private message to one participant; never broadcast to the room",
)
async def post_private(room_id: UUID, body: PrivateMessageCreate, me: Me, uow: Uow):
    out = MessageOut.model_validate(await svc.post_private(uow, me, room_id, body))
    await uow.commit()
    return out


@router.get(
    "/events",
    response_model=list[EventOut],
    summary="Durable events after a sequence number, for recovery after a gap",
)
async def list_events(
    room_id: UUID,
    me: Me,
    uow: Uow,
    after: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
):
    return await svc.list_events(uow, me, room_id, after=after, limit=limit)
