from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedMixin, IdMixin, JSONType
from app.db.enums import DicePurpose, enum_col


class DiceRoll(IdMixin, CreatedMixin, Base):
    __tablename__ = "dice_rolls"
    __table_args__ = (sa.Index("ix_dice_rolls_room_created", "room_id", "created_at"),)

    room_id: Mapped[UUID] = mapped_column(sa.ForeignKey("rooms.id", ondelete="CASCADE"))
    participant_id: Mapped[UUID] = mapped_column(sa.ForeignKey("participants.id"))
    character_id: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("characters.id", ondelete="SET NULL")
    )
    dice_expression: Mapped[str] = mapped_column(sa.String(40))
    result: Mapped[dict[str, Any]] = mapped_column(JSONType)
    purpose: Mapped[DicePurpose] = mapped_column(enum_col(DicePurpose, "dice_purpose"))
