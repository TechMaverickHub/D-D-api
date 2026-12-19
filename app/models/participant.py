from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedMixin, IdMixin, utcnow
from app.db.enums import ParticipantRole, enum_col


class Participant(IdMixin, CreatedMixin, Base):
    __tablename__ = "participants"
    __table_args__ = (
        # Exactly one DM per room, enforced by the database.
        sa.Index(
            "uq_participants_one_dm",
            "room_id",
            unique=True,
            postgresql_where=sa.text("role = 'dm'"),
            sqlite_where=sa.text("role = 'dm'"),
        ),
    )

    room_id: Mapped[UUID] = mapped_column(sa.ForeignKey("rooms.id", ondelete="CASCADE"), index=True)
    display_name: Mapped[str] = mapped_column(sa.String(40))
    role: Mapped[ParticipantRole] = mapped_column(enum_col(ParticipantRole, "participant_role"))
    session_token_hash: Mapped[str] = mapped_column(sa.String(64), unique=True)
    recovery_code_hash: Mapped[str | None] = mapped_column(sa.String(64))
    is_connected: Mapped[bool] = mapped_column(default=False)
    last_seen_at: Mapped[datetime] = mapped_column(default=utcnow)
    # Set when a player leaves: the slot is freed and the token stops working, but their
    # character and history stay.
    left_at: Mapped[datetime | None] = mapped_column()
