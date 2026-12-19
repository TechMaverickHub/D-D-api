"""Starting the adventure, scene changes and campaign state."""

from uuid import UUID

from app.adventures import whispering_woods as adventure
from app.core.exceptions import Conflict, NotFound
from app.core.permissions import require_dm
from app.db.base import utcnow
from app.db.enums import CampaignState, MapType, MessageType, RoomStatus, TokenType
from app.db.uow import UnitOfWork
from app.models.campaign import Campaign
from app.models.map import GameMap, MapToken
from app.models.participant import Participant
from app.repositories import campaigns as repo
from app.repositories import characters as characters_repo
from app.repositories import combats as combats_repo
from app.rules import map_rules
from app.schemas.campaign import CampaignOut, MapView
from app.services import chat_service, map_service, room_service


def _story_state(scene: dict, index: int, visited: list[str]) -> dict:
    return {
        "adventure": adventure.TITLE,
        "scene": scene["key"],
        "scene_index": index,
        "scene_count": len(adventure.MAPS),
        "visited": visited,
        "narration": scene["narration"],
    }


def _build_map(campaign: Campaign, scene: dict, index: int) -> GameMap:
    width, height = scene["grid"]
    return GameMap(
        campaign_id=campaign.id,
        name=scene["name"],
        map_type=MapType(scene["map_type"]),
        image_url=f"/assets/maps/{scene['key']}.png",
        grid_width=width,
        grid_height=height,
        is_active=index == 0,
        map_metadata={
            "key": scene["key"],
            "order": index,
            "discovered": index == 0,
            "revealed": map_rules.to_stored(set(scene["revealed"])),
            "player_start": [list(c) for c in scene["player_start"]],
            "narration": scene["narration"],
        },
    )


def _build_tokens(gm: GameMap, scene: dict) -> list[MapToken]:
    tokens = []
    for t in scene["tokens"]:
        stats = t.get("stats")
        meta = {**stats, "hp": stats["max_hp"], "defeated": False} if stats else {}
        slug = t["name"].lower().replace(" ", "_")
        tokens.append(
            MapToken(
                map_id=gm.id,
                token_type=TokenType(t["token_type"]),
                name=t["name"],
                asset_url=f"/assets/tokens/{slug}.png",
                grid_x=t["pos"][0],
                grid_y=t["pos"][1],
                visible_to_players=t["visible"],
                token_metadata=meta,
            )
        )
    return tokens


async def start_adventure(uow: UnitOfWork, me: Participant, room_id: UUID) -> Campaign:
    require_dm(me, room_id)
    room = await room_service.get_room_for(uow, me, room_id, lock=True)
    if room.status != RoomStatus.LOBBY:
        raise Conflict("The adventure has already started or the room is closed")
    if not await characters_repo.list_for_room(uow.session, room_id):
        raise Conflict("At least one player needs a character before the adventure can start")
    first = adventure.MAPS[0]
    campaign = Campaign(
        room_id=room_id,
        adventure_id=adventure.ADVENTURE_ID,
        campaign_state=CampaignState.ACTIVE,
        story_state=_story_state(first, 0, [first["key"]]),
        started_at=utcnow(),
    )
    uow.session.add(campaign)
    await uow.session.flush()
    for index, scene in enumerate(adventure.MAPS):
        gm = _build_map(campaign, scene, index)
        uow.session.add(gm)
        await uow.session.flush()
        uow.session.add_all(_build_tokens(gm, scene))
        if index == 0:
            campaign.current_map_id = gm.id
            await uow.session.flush()
            await map_service.ensure_player_tokens(uow, campaign, gm)
    room.status = RoomStatus.ACTIVE
    await uow.emit(
        room_id,
        me.id,
        "campaign.updated",
        {"state": "started", "story_state": campaign.story_state},
    )
    await uow.emit(room_id, me.id, "map.changed", {"map_id": str(campaign.current_map_id)})
    await chat_service.post_server_message(
        uow, room_id, MessageType.NARRATION, campaign.story_state["narration"]
    )
    return campaign


async def get_campaign(uow: UnitOfWork, me: Participant, room_id: UUID) -> Campaign:
    await room_service.get_room_for(uow, me, room_id)
    campaign = await repo.get_by_room(uow.session, room_id)
    if campaign is None:
        raise NotFound("The adventure has not started")
    return campaign


async def activate_map(uow: UnitOfWork, me: Participant, map_id: UUID) -> MapView:
    gm, campaign = await map_service.load_map(uow, me, map_id)
    require_dm(me, campaign.room_id)
    room = await room_service.get_room_for(uow, me, campaign.room_id)
    room_service.ensure_writable(room)
    if await combats_repo.get_active(uow.session, campaign.id):
        raise Conflict("End the running combat before changing the map")
    await repo.deactivate_maps(uow.session, campaign.id)
    gm.is_active = True
    gm.map_metadata = {**gm.map_metadata, "discovered": True}
    campaign.current_map_id = gm.id
    state = campaign.story_state
    visited = (
        [*state["visited"], gm.map_metadata["key"]]
        if (gm.map_metadata["key"] not in state["visited"])
        else state["visited"]
    )
    campaign.story_state = {
        **state,
        "scene": gm.map_metadata["key"],
        "scene_index": gm.map_metadata["order"],
        "visited": visited,
        "narration": gm.map_metadata["narration"],
    }
    await map_service.ensure_player_tokens(uow, campaign, gm)
    await uow.emit(
        campaign.room_id,
        me.id,
        "map.changed",
        {"map_id": str(gm.id), "name": gm.name, "map_type": gm.map_type.value},
    )
    await uow.emit(
        campaign.room_id,
        me.id,
        "campaign.updated",
        {"state": "scene_changed", "story_state": campaign.story_state},
    )
    await chat_service.post_server_message(
        uow, campaign.room_id, MessageType.NARRATION, gm.map_metadata["narration"]
    )
    return await map_service.map_view(uow, me, gm)


def campaign_out(campaign: Campaign) -> CampaignOut:
    return CampaignOut.model_validate(campaign)
