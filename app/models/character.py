from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, JSONType, TimestampMixin


class Character(IdMixin, TimestampMixin, Base):
    __tablename__ = "characters"
    __table_args__ = (
        sa.UniqueConstraint("participant_id", name="uq_characters_participant"),
        sa.CheckConstraint("current_hp >= 0 AND current_hp <= max_hp", name="hp_bounds"),
    )

    room_id: Mapped[UUID] = mapped_column(sa.ForeignKey("rooms.id", ondelete="CASCADE"), index=True)
    participant_id: Mapped[UUID] = mapped_column(sa.ForeignKey("participants.id"))
    name: Mapped[str] = mapped_column(sa.String(40))
    species: Mapped[str] = mapped_column(sa.String(20))
    character_class: Mapped[str] = mapped_column(sa.String(20))
    background: Mapped[str] = mapped_column(sa.String(100), default="")
    appearance: Mapped[str] = mapped_column(sa.Text, default="")
    level: Mapped[int] = mapped_column(default=1)
    stats: Mapped[dict[str, Any]] = mapped_column(JSONType)
    max_hp: Mapped[int]
    current_hp: Mapped[int]
    armor: Mapped[int]
    abilities: Mapped[list[Any]] = mapped_column(JSONType)
    equipment: Mapped[list[Any]] = mapped_column(JSONType)
