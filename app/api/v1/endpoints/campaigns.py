from uuid import UUID

from fastapi import APIRouter, status

from app.api.deps import Me, Uow
from app.schemas.campaign import (
    CampaignOut,
    MapSummary,
    MapView,
    RevealRequest,
    TokenCreate,
    TokenOut,
    TokenPosition,
    TokenVisibility,
)
from app.services import campaign_service, map_service

router = APIRouter(tags=["campaign and maps"])


@router.post(
    "/rooms/{room_id}/start-adventure",
    response_model=CampaignOut,
    status_code=status.HTTP_201_CREATED,
    summary="DM starts The Whispering Woods (needs at least one character)",
)
async def start_adventure(room_id: UUID, me: Me, uow: Uow):
    out = campaign_service.campaign_out(await campaign_service.start_adventure(uow, me, room_id))
    await uow.commit()
    return out


@router.get("/rooms/{room_id}/campaign", response_model=CampaignOut, summary="Campaign state")
async def get_campaign(room_id: UUID, me: Me, uow: Uow):
    return await campaign_service.get_campaign(uow, me, room_id)


@router.get(
    "/campaigns/{campaign_id}/maps",
    response_model=list[MapSummary],
    summary="Maps (players see only the ones reached so far)",
)
async def list_maps(campaign_id: UUID, me: Me, uow: Uow):
    return await map_service.list_maps(uow, me, campaign_id)


@router.get(
    "/maps/{map_id}",
    response_model=MapView,
    summary="A map with its fog and the tokens the caller may see",
)
async def get_map(map_id: UUID, me: Me, uow: Uow):
    return await map_service.get_map_view(uow, me, map_id)


@router.post(
    "/maps/{map_id}/activate", response_model=MapView, summary="DM makes this the current scene"
)
async def activate_map(map_id: UUID, me: Me, uow: Uow):
    out = await campaign_service.activate_map(uow, me, map_id)
    await uow.commit()
    return out


@router.post(
    "/maps/{map_id}/reveal", response_model=MapView, summary="DM reveals (or re-hides) grid cells"
)
async def reveal(map_id: UUID, body: RevealRequest, me: Me, uow: Uow):
    out = await map_service.reveal(uow, me, map_id, body)
    await uow.commit()
    return out


@router.post(
    "/maps/{map_id}/tokens",
    response_model=TokenOut,
    status_code=status.HTTP_201_CREATED,
    summary="DM adds a token",
)
async def add_token(map_id: UUID, body: TokenCreate, me: Me, uow: Uow):
    out = await map_service.add_token(uow, me, map_id, body)
    await uow.commit()
    return out


@router.patch(
    "/map-tokens/{token_id}/position",
    response_model=TokenOut,
    summary="Move a token (DM: any; player: own token in exploration)",
)
async def move_token(token_id: UUID, body: TokenPosition, me: Me, uow: Uow):
    out = await map_service.move_token(uow, me, token_id, body.grid_x, body.grid_y)
    await uow.commit()
    return out


@router.patch(
    "/map-tokens/{token_id}/visibility",
    response_model=TokenOut,
    summary="DM shows or hides a token",
)
async def set_visibility(token_id: UUID, body: TokenVisibility, me: Me, uow: Uow):
    out = await map_service.set_visibility(uow, me, token_id, body.visible_to_players)
    await uow.commit()
    return out
