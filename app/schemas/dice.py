from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import Field

from app.db.enums import DicePurpose
from app.schemas.common import Request, Response


class DiceRollRequest(Request):
    expression: Annotated[str, Field(min_length=2, max_length=40)]
    purpose: DicePurpose = DicePurpose.CUSTOM
    character_id: UUID | None = None
    advantage: bool = False
    disadvantage: bool = False


class DiceRollOut(Response):
    id: UUID
    room_id: UUID
    participant_id: UUID
    character_id: UUID | None
    dice_expression: str
    purpose: DicePurpose
    result: dict[str, Any]
    created_at: datetime
