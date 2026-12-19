from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import Field

from app.db.enums import MessageType, Visibility
from app.schemas.common import Request, Response

Content = Annotated[str, Field(min_length=1, max_length=2000, pattern=r"^[^\x00]+$")]


class MessageCreate(Request):
    content: Content
    message_type: MessageType = MessageType.CHAT
    visibility: Visibility = Visibility.SHARED


class PrivateMessageCreate(Request):
    recipient_id: UUID
    content: Content


class MessageOut(Response):
    id: UUID
    room_id: UUID
    participant_id: UUID
    message_type: MessageType
    content: str
    visibility: Visibility
    recipient_id: UUID | None
    created_at: datetime


class EventOut(Response):
    event_id: UUID
    event_type: str
    room_id: UUID
    actor_id: UUID | None
    sequence: int
    timestamp: datetime
    payload: dict[str, Any]
