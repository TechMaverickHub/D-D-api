from datetime import datetime
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, JSONType, TimestampMixin
from app.db.enums import CampaignState, enum_col


class Campaign(IdMixin, TimestampMixin, Base):
    __tablename__ = "campaigns"

    room_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("rooms.id", ondelete="CASCADE"), unique=True
    )
    adventure_id: Mapped[str] = mapped_column(sa.String(50))
    current_map_id: Mapped[UUID | None] = mapped_column(sa.Uuid)  # no FK: maps point back here
    story_state: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    campaign_state: Mapped[CampaignState] = mapped_column(
        enum_col(CampaignState, "campaign_state"), default=CampaignState.ACTIVE
    )
    started_at: Mapped[datetime | None] = mapped_column()
