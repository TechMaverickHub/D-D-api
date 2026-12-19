from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import Field, SecretStr

from app.db.enums import ParticipantRole, RoomStatus
from app.schemas.campaign import CampaignOut, MapView
from app.schemas.character import CharacterOut
from app.schemas.common import Request, Response

DisplayName = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[^\x00-\x1f\x7f]+$")]
Pin = Annotated[SecretStr, Field(min_length=4, max_length=32)]


class RoomCreate(Request):
    name: Annotated[str, Field(min_length=1, max_length=100)]
    pin: Pin
    display_name: DisplayName = "Dungeon Master"


class RoomJoin(Request):
    room_code: Annotated[str, Field(min_length=3, max_length=12)]
    display_name: DisplayName


class VerifyHost(Request):
    pin: Pin


class Reconnect(Request):
    """Omit the body to reconnect with the bearer token; send both fields to recover a lost one."""

    participant_id: UUID | None = None
    recovery_code: Annotated[str, Field(min_length=8, max_length=200)] | None = None


class ParticipantOut(Response):
    id: UUID
    display_name: str
    role: ParticipantRole
    is_connected: bool
    last_seen_at: datetime


class RoomOut(Response):
    id: UUID
    room_code: str
    name: str
    status: RoomStatus
    max_players: int
    dm_participant_id: UUID
    created_at: datetime
    updated_at: datetime


class Credentials(Response):
    """Shown once: the token is the guest's bearer credential."""

    session_token: str
    recovery_code: str | None = None


class RoomSession(Credentials):
    room: RoomOut
    participant: ParticipantOut


class Snapshot(Response):
    """Authoritative state for a client that (re)connects."""

    room: RoomOut
    participants: list[ParticipantOut]
    characters: list[CharacterOut]
    campaign: CampaignOut | None
    current_map: MapView | None
    last_sequence: int


class ReconnectOut(Response):
    participant: ParticipantOut
    session_token: str | None = None
    snapshot: Snapshot
