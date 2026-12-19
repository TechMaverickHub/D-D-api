from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, JSONType, TimestampMixin
from app.db.enums import RoomStatus, enum_col


class Room(IdMixin, TimestampMixin, Base):
    __tablename__ = "rooms"

    room_code: Mapped[str] = mapped_column(sa.String(12), unique=True)
    name: Mapped[str] = mapped_column(sa.String(100))
    host_pin_hash: Mapped[str] = mapped_column(sa.String(255))
    # No FK: rooms and participants reference each other. The service and the one-DM partial
    # index on participants keep it consistent.
    dm_participant_id: Mapped[UUID] = mapped_column(sa.Uuid, index=True)
    status: Mapped[RoomStatus] = mapped_column(
        enum_col(RoomStatus, "room_status"), default=RoomStatus.LOBBY
    )
    max_players: Mapped[int] = mapped_column(default=4)
    settings: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    # Last sequence number handed out; incremented atomically per event (see UnitOfWork.emit).
    event_seq: Mapped[int] = mapped_column(default=0)
