"""Session-level DM controls: pause, resume, end the session."""

from uuid import UUID

from app.core.exceptions import Conflict
from app.core.permissions import require_dm
from app.db.enums import CampaignState, RoomStatus
from app.db.uow import UnitOfWork
from app.models.participant import Participant
from app.models.room import Room
from app.repositories import campaigns as campaigns_repo
from app.services import combat_service, room_service


async def pause(uow: UnitOfWork, me: Participant, room_id: UUID) -> Room:
    require_dm(me, room_id)
    room = await room_service.get_room_for(uow, me, room_id, lock=True)
    if room.status != RoomStatus.ACTIVE:
        raise Conflict("Only an active session can be paused")
    room.status = RoomStatus.PAUSED
    await _set_campaign_state(uow, room_id, CampaignState.PAUSED)
    await uow.emit(room_id, me.id, "room.paused", {})
    return room


async def resume(uow: UnitOfWork, me: Participant, room_id: UUID) -> Room:
    require_dm(me, room_id)
    room = await room_service.get_room_for(uow, me, room_id, lock=True)
    if room.status != RoomStatus.PAUSED:
        raise Conflict("The session is not paused")
    room.status = RoomStatus.ACTIVE
    await _set_campaign_state(uow, room_id, CampaignState.ACTIVE)
    await uow.emit(room_id, me.id, "room.resumed", {})
    return room


async def end_session(uow: UnitOfWork, me: Participant, room_id: UUID) -> Room:
    require_dm(me, room_id)
    room = await room_service.get_room_for(uow, me, room_id, lock=True)
    if room.status not in (RoomStatus.ACTIVE, RoomStatus.PAUSED):
        raise Conflict("There is no running session to end")
    await combat_service.close_active_combat(uow, room_id, me.id, "session_ended")
    room.status = RoomStatus.COMPLETED
    await _set_campaign_state(uow, room_id, CampaignState.COMPLETED)
    await uow.emit(room_id, me.id, "room.completed", {})
    return room


async def _set_campaign_state(uow: UnitOfWork, room_id: UUID, state: CampaignState) -> None:
    campaign = await campaigns_repo.get_by_room(uow.session, room_id)
    if campaign is not None:
        campaign.campaign_state = state
        await uow.emit(room_id, None, "campaign.updated", {"state": state.value})
