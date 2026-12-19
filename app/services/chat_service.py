"""Chat, narration and announcements, with per-viewer visibility."""

from datetime import datetime
from uuid import UUID

from app.core.exceptions import Forbidden, InvalidInput, NotFound
from app.core.permissions import is_dm
from app.db.enums import MessageType, Visibility
from app.db.uow import UnitOfWork
from app.models.chat_message import ChatMessage
from app.models.game_event import GameEvent
from app.models.participant import Participant
from app.repositories import chat as repo
from app.repositories import events as events_repo
from app.repositories import rooms as rooms_repo
from app.schemas.chat import EventOut, MessageCreate, MessageOut, PrivateMessageCreate
from app.services import room_service

DM_ONLY_TYPES = {MessageType.NARRATION, MessageType.ANNOUNCEMENT}


async def _store_and_announce(uow: UnitOfWork, message: ChatMessage) -> ChatMessage:
    """Shared messages go to the room channel, DM-only ones to the DM's, private ones only to
    the recipient. Nothing private ever touches `room:{id}`."""
    uow.session.add(message)
    await uow.session.flush()
    payload = {"message": MessageOut.model_validate(message).model_dump(mode="json")}
    if message.visibility == Visibility.SHARED:
        audience, recipients = "room", ()
    elif message.visibility == Visibility.DM_ONLY:
        audience, recipients = "dm", ()
    else:
        audience, recipients = "participants", (message.recipient_id,)
    await uow.emit(
        message.room_id,
        message.participant_id,
        "chat.message",
        payload,
        durable=False,
        audience=audience,
        recipients=recipients,
    )
    return message


async def post_message(
    uow: UnitOfWork, me: Participant, room_id: UUID, data: MessageCreate
) -> ChatMessage:
    room_service.ensure_writable(await room_service.get_room_for(uow, me, room_id))
    if data.message_type == MessageType.SYSTEM:
        raise Forbidden("System messages are written by the server")
    if data.message_type in DM_ONLY_TYPES:
        if not is_dm(me):
            raise Forbidden("Only the DM can post narration or announcements")
        if data.visibility != Visibility.SHARED:
            raise InvalidInput("Narration and announcements are shared with the room")
    if data.visibility == Visibility.PRIVATE:
        raise InvalidInput("Use the private message endpoint")
    return await _store_and_announce(
        uow,
        ChatMessage(
            room_id=room_id,
            participant_id=me.id,
            message_type=data.message_type,
            content=data.content,
            visibility=data.visibility,
        ),
    )


async def post_private(
    uow: UnitOfWork, me: Participant, room_id: UUID, data: PrivateMessageCreate
) -> ChatMessage:
    room_service.ensure_writable(await room_service.get_room_for(uow, me, room_id))
    recipient = await rooms_repo.get_participant(uow.session, data.recipient_id)
    if recipient is None or recipient.room_id != room_id or recipient.left_at is not None:
        raise NotFound("Recipient not found")
    if recipient.id == me.id:
        raise InvalidInput("You cannot message yourself")
    return await _store_and_announce(
        uow,
        ChatMessage(
            room_id=room_id,
            participant_id=me.id,
            recipient_id=recipient.id,
            message_type=MessageType.CHAT,
            content=data.content,
            visibility=Visibility.PRIVATE,
        ),
    )


async def post_server_message(
    uow: UnitOfWork, room_id: UUID, message_type: MessageType, content: str
) -> None:
    """Narration and system notices, attributed to the DM's seat."""
    dm = await rooms_repo.get_dm(uow.session, room_id)
    if dm is not None:
        await _store_and_announce(
            uow,
            ChatMessage(
                room_id=room_id,
                participant_id=dm.id,
                message_type=message_type,
                content=content,
                visibility=Visibility.SHARED,
            ),
        )


async def list_messages(
    uow: UnitOfWork, me: Participant, room_id: UUID, *, limit: int, before: datetime | None
) -> list[ChatMessage]:
    await room_service.get_room_for(uow, me, room_id)
    return await repo.visible_messages(
        uow.session, room_id, me.id, is_dm(me), limit=limit, before=before
    )


async def list_events(
    uow: UnitOfWork, me: Participant, room_id: UUID, *, after: int, limit: int
) -> list[EventOut]:
    await room_service.get_room_for(uow, me, room_id)
    rows: list[GameEvent] = await events_repo.after(
        uow.session, room_id, after, include_dm_only=is_dm(me), limit=limit
    )
    return [
        EventOut(
            event_id=e.id,
            event_type=e.event_type,
            room_id=e.room_id,
            actor_id=e.actor_id,
            sequence=e.sequence,
            timestamp=e.created_at,
            payload=e.payload,
        )
        for e in rows
    ]
