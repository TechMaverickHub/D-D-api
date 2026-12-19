from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, JSONType
from app.db.enums import MapType, TokenType, enum_col


class GameMap(IdMixin, Base):
    __tablename__ = "maps"

    campaign_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("campaigns.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(sa.String(100))
    map_type: Mapped[MapType] = mapped_column(enum_col(MapType, "map_type"))
    image_url: Mapped[str] = mapped_column(sa.Text, default="")
    grid_width: Mapped[int]
    grid_height: Mapped[int]
    is_active: Mapped[bool] = mapped_column(default=False)
    # Holds the adventure key, scene order and fog: {"revealed": [[x, y], ...]}.
    map_metadata: Mapped[dict[str, Any]] = mapped_column("metadata", JSONType, default=dict)


class MapToken(IdMixin, Base):
    __tablename__ = "map_tokens"
    __table_args__ = (sa.CheckConstraint("grid_x >= 0 AND grid_y >= 0", name="grid_non_negative"),)

    map_id: Mapped[UUID] = mapped_column(sa.ForeignKey("maps.id", ondelete="CASCADE"), index=True)
    character_id: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("characters.id", ondelete="CASCADE")
    )
    token_type: Mapped[TokenType] = mapped_column(enum_col(TokenType, "token_type"))
    name: Mapped[str] = mapped_column(sa.String(60))
    asset_url: Mapped[str] = mapped_column(sa.Text, default="")
    grid_x: Mapped[int]
    grid_y: Mapped[int]
    visible_to_players: Mapped[bool] = mapped_column(default=True)
    # Enemy stats live here: {"max_hp", "hp", "armor", "attack_bonus", "damage", "defeated"}.
    token_metadata: Mapped[dict[str, Any]] = mapped_column("metadata", JSONType, default=dict)
