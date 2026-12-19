from datetime import datetime
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, JSONType
from app.db.enums import CombatStatus, enum_col


class Combat(IdMixin, Base):
    __tablename__ = "combats"
    __table_args__ = (
        # One running encounter per campaign, even under concurrent "start" requests.
        sa.Index(
            "uq_combats_one_active",
            "campaign_id",
            unique=True,
            postgresql_where=sa.text("status = 'active'"),
            sqlite_where=sa.text("status = 'active'"),
        ),
    )

    campaign_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("campaigns.id", ondelete="CASCADE"), index=True
    )
    map_id: Mapped[UUID] = mapped_column(sa.ForeignKey("maps.id", ondelete="CASCADE"))
    status: Mapped[CombatStatus] = mapped_column(
        enum_col(CombatStatus, "combat_status"), default=CombatStatus.ACTIVE
    )
    current_turn_index: Mapped[int] = mapped_column(default=0)
    round_number: Mapped[int] = mapped_column(default=1)
    initiative_order: Mapped[list[Any]] = mapped_column(JSONType)
    # Per-turn bookkeeping and the final outcome: {"movement_used", "action_used", "outcome"}.
    turn_state: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    started_at: Mapped[datetime]
    completed_at: Mapped[datetime | None] = mapped_column()
