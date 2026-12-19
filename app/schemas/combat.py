from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import Field

from app.db.enums import CombatStatus
from app.schemas.campaign import Coord
from app.schemas.common import Request, Response


class Hp(Response):
    current: int
    max: int


class CombatantOut(Response):
    token_id: UUID
    kind: str
    character_id: UUID | None
    name: str
    initiative: int
    defending: bool
    status: str
    hp: Hp | None  # exact HP for player characters and for the DM; hidden for enemies
    is_active: bool


class CombatOut(Response):
    id: UUID
    campaign_id: UUID
    map_id: UUID
    status: CombatStatus
    round_number: int
    current_turn_index: int
    active_token_id: UUID | None
    order: list[CombatantOut]
    movement_used: int
    movement_left: int
    action_used: bool
    outcome: str | None
    started_at: datetime
    completed_at: datetime | None


class ActionOut(Response):
    combat: CombatOut
    result: dict[str, Any]


class CombatStart(Request):
    pass


class AttackOverride(Request):
    """DM-only: force the result of an attack."""

    hit: bool | None = None
    damage: Annotated[int, Field(ge=0, le=999)] | None = None


class AttackRequest(Request):
    target_token_id: UUID
    override: AttackOverride | None = None


class MoveRequest(Request):
    grid_x: Coord
    grid_y: Coord


class HpAmount(Request):
    amount: Annotated[int, Field(ge=1, le=999)]


class HpSet(Request):
    current_hp: Annotated[int, Field(ge=0, le=999)] | None = None
    max_hp: Annotated[int, Field(ge=1, le=999)] | None = None
