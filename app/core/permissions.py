"""Role checks shared by every service."""

from uuid import UUID

from app.core.exceptions import Forbidden
from app.db.enums import ParticipantRole
from app.models.participant import Participant


def require_member(me: Participant, room_id: UUID) -> None:
    if me.room_id != room_id:
        raise Forbidden("Not a member of this room")


def require_dm(me: Participant, room_id: UUID) -> None:
    require_member(me, room_id)
    if me.role != ParticipantRole.DM:
        raise Forbidden("Only the DM can do this")


def is_dm(me: Participant) -> bool:
    return me.role == ParticipantRole.DM
