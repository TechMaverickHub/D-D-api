from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedMixin, IdMixin
from app.db.enums import MessageType, Visibility, enum_col


class ChatMessage(IdMixin, CreatedMixin, Base):
    __tablename__ = "chat_messages"
    __table_args__ = (sa.Index("ix_chat_messages_room_created", "room_id", "created_at"),)

    room_id: Mapped[UUID] = mapped_column(sa.ForeignKey("rooms.id", ondelete="CASCADE"))
    participant_id: Mapped[UUID] = mapped_column(sa.ForeignKey("participants.id"))
    message_type: Mapped[MessageType] = mapped_column(enum_col(MessageType, "message_type"))
    content: Mapped[str] = mapped_column(sa.Text)
    visibility: Mapped[Visibility] = mapped_column(enum_col(Visibility, "message_visibility"))
    recipient_id: Mapped[UUID | None] = mapped_column(sa.ForeignKey("participants.id"))
