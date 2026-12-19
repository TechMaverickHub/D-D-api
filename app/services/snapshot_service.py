"""The authoritative state a client reloads after (re)connecting."""

from app.db.uow import UnitOfWork
from app.models.participant import Participant
from app.models.room import Room
from app.repositories import campaigns as campaigns_repo
from app.repositories import characters as characters_repo
from app.repositories import rooms as rooms_repo
from app.schemas.campaign import CampaignOut
from app.schemas.character import CharacterOut
from app.schemas.room import ParticipantOut, RoomOut, Snapshot
from app.services import map_service


async def build(uow: UnitOfWork, me: Participant, room: Room) -> Snapshot:
    session = uow.session
    await session.refresh(room, ["event_seq"])  # the counter is bumped by UPDATE, not the ORM
    campaign = await campaigns_repo.get_by_room(session, room.id)
    current_map = None
    if campaign is not None and campaign.current_map_id is not None:
        gm = await campaigns_repo.get_map(session, campaign.current_map_id)
        current_map = await map_service.map_view(uow, me, gm) if gm else None
    return Snapshot(
        room=RoomOut.model_validate(room),
        participants=[
            ParticipantOut.model_validate(p)
            for p in await rooms_repo.list_participants(session, room.id)
        ],
        characters=[
            CharacterOut.model_validate(c)
            for c in await characters_repo.list_for_room(session, room.id)
        ],
        campaign=CampaignOut.model_validate(campaign) if campaign else None,
        current_map=current_map,
        last_sequence=room.event_seq,
    )
