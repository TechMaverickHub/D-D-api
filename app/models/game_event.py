from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedMixin, IdMixin, JSONType


class GameEvent(IdMixin, CreatedMixin, Base):
    __tablename__ = "game_events"
    __table_args__ = (sa.UniqueConstraint("room_id", "sequence", name="uq_game_events_sequence"),)

    room_id: Mapped[UUID] = mapped_column(sa.ForeignKey("rooms.id", ondelete="CASCADE"))
    actor_id: Mapped[UUID | None] = mapped_column(sa.Uuid)
    event_type: Mapped[str] = mapped_column(sa.String(50))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType)
    sequence: Mapped[int]
    # Events about hidden things (a concealed enemy moving) are only served to the DM.
    dm_only: Mapped[bool] = mapped_column(default=False)
