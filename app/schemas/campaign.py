from datetime import datetime
from typing import Annotated, Any, Self
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from app.db.enums import CampaignState, MapType, TokenType
from app.rules import dice_rules
from app.schemas.common import Request, Response

Coord = Annotated[int, Field(ge=0, le=199)]


class CampaignOut(Response):
    id: UUID
    room_id: UUID
    adventure_id: str
    current_map_id: UUID | None
    story_state: dict[str, Any]
    campaign_state: CampaignState
    updated_at: datetime


class MapSummary(Response):
    id: UUID
    name: str
    map_type: MapType
    is_active: bool
    key: str
    order: int


class TokenOut(Response):
    id: UUID
    map_id: UUID
    character_id: UUID | None
    token_type: TokenType
    name: str
    asset_url: str
    grid_x: int
    grid_y: int
    visible_to_players: bool
    metadata: dict[str, Any]


class MapView(Response):
    id: UUID
    campaign_id: UUID
    name: str
    map_type: MapType
    image_url: str
    grid_width: int
    grid_height: int
    is_active: bool
    revealed: list[list[int]]
    tokens: list[TokenOut]


class Rect(Request):
    x: Coord
    y: Coord
    width: Annotated[int, Field(ge=1, le=100)]
    height: Annotated[int, Field(ge=1, le=100)]


class RevealRequest(Request):
    """Either explicit cells or one rectangle. `hide` takes the cells back into the fog."""

    cells: Annotated[list[tuple[Coord, Coord]], Field(min_length=1, max_length=500)] | None = None
    rect: Rect | None = None
    hide: bool = False

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.cells is None) == (self.rect is None):
            raise ValueError("Send either cells or rect")
        return self


class EnemyStats(Request):
    max_hp: Annotated[int, Field(ge=1, le=500)]
    armor: Annotated[int, Field(ge=5, le=30)]
    attack_bonus: Annotated[int, Field(ge=-5, le=15)]
    damage: Annotated[str, Field(max_length=20)]
    range: Annotated[int, Field(ge=1, le=12)] = 1
    initiative_bonus: Annotated[int, Field(ge=-5, le=10)] = 0

    @field_validator("damage")
    @classmethod
    def _valid_damage(cls, value: str) -> str:
        try:
            return dice_rules.parse(value).text
        except dice_rules.DiceError as exc:
            raise ValueError(str(exc)) from exc


class TokenCreate(Request):
    token_type: TokenType
    name: Annotated[str, Field(min_length=1, max_length=60)]
    asset_url: Annotated[str, Field(max_length=500)] = ""
    grid_x: Coord
    grid_y: Coord
    visible_to_players: bool = True
    character_id: UUID | None = None
    stats: EnemyStats | None = None  # required for enemies, refused for everything else

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if (self.token_type == TokenType.ENEMY) != (self.stats is not None):
            raise ValueError("stats are required for enemy tokens and only for them")
        if self.character_id is not None and self.token_type != TokenType.PLAYER:
            raise ValueError("character_id is only for player tokens")
        return self


class TokenPosition(Request):
    grid_x: Coord
    grid_y: Coord


class TokenVisibility(Request):
    visible_to_players: bool
