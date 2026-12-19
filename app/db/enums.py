"""String enums stored as VARCHAR with a CHECK constraint (portable to SQLite and Postgres)."""

from enum import StrEnum

import sqlalchemy as sa


def enum_col(enum_cls: type[StrEnum], name: str) -> sa.Enum:
    return sa.Enum(
        enum_cls,
        name=name,
        native_enum=False,
        length=20,
        create_constraint=True,
        values_callable=lambda e: [m.value for m in e],
    )


class RoomStatus(StrEnum):
    LOBBY = "lobby"
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class ParticipantRole(StrEnum):
    DM = "dm"
    PLAYER = "player"


class CampaignState(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"


class MapType(StrEnum):
    EXPLORATION = "exploration"
    TACTICAL = "tactical"


class TokenType(StrEnum):
    PLAYER = "player"
    ENEMY = "enemy"
    NPC = "npc"
    OBJECT = "object"


class CombatStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    COMPLETED = "completed"


class DicePurpose(StrEnum):
    ATTACK = "attack"
    DAMAGE = "damage"
    INITIATIVE = "initiative"
    ABILITY_CHECK = "ability_check"
    CHECK = "check"
    CUSTOM = "custom"


class MessageType(StrEnum):
    CHAT = "chat"
    NARRATION = "narration"
    ANNOUNCEMENT = "announcement"
    SYSTEM = "system"


class Visibility(StrEnum):
    SHARED = "shared"
    DM_ONLY = "dm_only"
    PRIVATE = "private"
