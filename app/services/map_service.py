"""Maps, tokens, fog of war and token movement."""

from uuid import UUID

from app.core.exceptions import Conflict, Forbidden, InvalidInput, NotFound
from app.core.permissions import is_dm, require_dm
from app.db.enums import MapType, TokenType
from app.db.uow import UnitOfWork
from app.models.campaign import Campaign
from app.models.character import Character
from app.models.map import GameMap, MapToken
from app.models.participant import Participant
from app.repositories import campaigns as repo
from app.repositories import characters as characters_repo
from app.repositories import combats as combats_repo
from app.rules import combat_rules, map_rules
from app.schemas.campaign import (
    EnemyStats,
    MapSummary,
    MapView,
    RevealRequest,
    TokenCreate,
    TokenOut,
)
from app.services import room_service

EXPLORATION_MAX_STEP = 8  # cells per move outside combat


def token_view(token: MapToken, dm: bool) -> TokenOut:
    """Players never see enemy HP or stat blocks; they get a coarse health label instead."""
    meta = token.token_metadata
    if dm:
        shown = dict(meta)
    elif token.token_type == TokenType.ENEMY:
        shown = {"status": combat_rules.health_status(meta["hp"], meta["max_hp"])}
    else:
        shown = {}
    return TokenOut(
        id=token.id,
        map_id=token.map_id,
        character_id=token.character_id,
        token_type=token.token_type,
        name=token.name,
        asset_url=token.asset_url,
        grid_x=token.grid_x,
        grid_y=token.grid_y,
        visible_to_players=token.visible_to_players,
        metadata=shown,
    )


def _revealed(gm: GameMap) -> set[map_rules.Cell]:
    return map_rules.to_set(gm.map_metadata.get("revealed", []))


def is_seen_by_players(token: MapToken, gm: GameMap) -> bool:
    return token.visible_to_players and (token.grid_x, token.grid_y) in _revealed(gm)


async def load_map(uow: UnitOfWork, me: Participant, map_id: UUID) -> tuple[GameMap, Campaign]:
    """Maps of other rooms, and maps the players have not reached yet, do not exist for `me`."""
    gm = await repo.get_map(uow.session, map_id)
    campaign = await repo.get(uow.session, gm.campaign_id) if gm else None
    if gm is None or campaign is None or campaign.room_id != me.room_id:
        raise NotFound("Map not found")
    if not is_dm(me) and not gm.map_metadata.get("discovered"):
        raise NotFound("Map not found")
    return gm, campaign


async def list_maps(uow: UnitOfWork, me: Participant, campaign_id: UUID) -> list[MapSummary]:
    campaign = await repo.get(uow.session, campaign_id)
    if campaign is None or campaign.room_id != me.room_id:
        raise NotFound("Campaign not found")
    return [
        MapSummary(
            id=m.id,
            name=m.name,
            map_type=m.map_type,
            is_active=m.is_active,
            key=m.map_metadata["key"],
            order=m.map_metadata["order"],
        )
        for m in await repo.list_maps(uow.session, campaign_id)
        if is_dm(me) or m.map_metadata.get("discovered")
    ]


async def map_view(uow: UnitOfWork, me: Participant, gm: GameMap) -> MapView:
    dm = is_dm(me)
    tokens = await repo.list_tokens(uow.session, gm.id)
    shown = [t for t in tokens if dm or is_seen_by_players(t, gm)]
    return MapView(
        id=gm.id,
        campaign_id=gm.campaign_id,
        name=gm.name,
        map_type=gm.map_type,
        image_url=gm.image_url,
        grid_width=gm.grid_width,
        grid_height=gm.grid_height,
        is_active=gm.is_active,
        revealed=gm.map_metadata.get("revealed", []),
        tokens=[token_view(t, dm) for t in shown],
    )


async def get_map_view(uow: UnitOfWork, me: Participant, map_id: UUID) -> MapView:
    gm, _ = await load_map(uow, me, map_id)
    return await map_view(uow, me, gm)


def _check_bounds(gm: GameMap, x: int, y: int) -> None:
    if not map_rules.in_bounds(x, y, gm.grid_width, gm.grid_height):
        raise InvalidInput(
            "Position is outside the map",
            details=[{"field": "grid_x/grid_y", "message": "outside the map"}],
        )


async def reveal(uow: UnitOfWork, me: Participant, map_id: UUID, data: RevealRequest) -> MapView:
    gm, campaign = await load_map(uow, me, map_id)
    require_dm(me, campaign.room_id)
    cells = (
        set(data.cells)
        if data.cells is not None
        else set(map_rules.rect_cells(**data.rect.model_dump()))
    )
    for x, y in cells:
        _check_bounds(gm, x, y)
    current = _revealed(gm)
    updated = current - cells if data.hide else current | cells
    gm.map_metadata = {**gm.map_metadata, "revealed": map_rules.to_stored(updated)}
    await uow.emit(
        campaign.room_id,
        me.id,
        "map.revealed",
        {
            "map_id": str(gm.id),
            "hidden": data.hide,
            "cells": map_rules.to_stored(cells),
        },
    )
    return await map_view(uow, me, gm)


async def add_token(uow: UnitOfWork, me: Participant, map_id: UUID, data: TokenCreate) -> TokenOut:
    gm, campaign = await load_map(uow, me, map_id)
    require_dm(me, campaign.room_id)
    _check_bounds(gm, data.grid_x, data.grid_y)
    metadata: dict = {}
    if data.stats is not None:
        metadata = {**data.stats.model_dump(), "hp": data.stats.max_hp, "defeated": False}
    if data.character_id is not None:
        character = await characters_repo.get(uow.session, data.character_id)
        if character is None or character.room_id != campaign.room_id:
            raise NotFound("Character not found")
    token = MapToken(
        map_id=gm.id,
        character_id=data.character_id,
        token_type=data.token_type,
        name=data.name,
        asset_url=data.asset_url,
        grid_x=data.grid_x,
        grid_y=data.grid_y,
        visible_to_players=data.visible_to_players,
        token_metadata=metadata,
    )
    uow.session.add(token)
    await uow.session.flush()
    await _emit_token(uow, campaign, gm, token, "token.added", me)
    return token_view(token, True)


async def _emit_token(
    uow: UnitOfWork,
    campaign: Campaign,
    gm: GameMap,
    token: MapToken,
    event: str,
    actor: Participant,
    extra: dict | None = None,
) -> None:
    """Room-wide when players can see the token, otherwise DM-only so nothing leaks."""
    seen = is_seen_by_players(token, gm)
    payload = {
        "map_id": str(gm.id),
        "token": token_view(token, not seen).model_dump(mode="json"),
        **(extra or {}),
    }
    await uow.emit(campaign.room_id, actor.id, event, payload, audience="room" if seen else "dm")


async def ensure_player_tokens(uow: UnitOfWork, campaign: Campaign, gm: GameMap) -> None:
    """Every character has a token on the active map, placed at the map's start cells."""
    characters = await characters_repo.list_for_room(uow.session, campaign.room_id)
    existing = await repo.list_tokens(uow.session, gm.id)
    have = {t.character_id for t in existing if t.character_id}
    taken = {(t.grid_x, t.grid_y) for t in existing}
    starts = [tuple(c) for c in gm.map_metadata.get("player_start", [])]
    for character in characters:
        if character.id in have:
            continue
        x, y = _free_cell(gm, starts, taken)
        taken.add((x, y))
        uow.session.add(
            MapToken(
                map_id=gm.id,
                character_id=character.id,
                token_type=TokenType.PLAYER,
                name=character.name,
                asset_url=f"/assets/tokens/{character.character_class.lower()}.png",
                grid_x=x,
                grid_y=y,
                visible_to_players=True,
                token_metadata={},
            )
        )
    await uow.session.flush()


def _free_cell(gm: GameMap, starts: list, taken: set) -> map_rules.Cell:
    for cell in [*starts, *map_rules.rect_cells(0, 0, gm.grid_width, gm.grid_height)]:
        if tuple(cell) not in taken:
            return tuple(cell)
    raise Conflict("No free cell on the map")


async def on_character_created(uow: UnitOfWork, character: Character) -> None:
    """A character created mid-adventure joins the current map straight away."""
    campaign = await repo.get_by_room(uow.session, character.room_id)
    if campaign is None or campaign.current_map_id is None:
        return
    gm = await repo.get_map(uow.session, campaign.current_map_id)
    if gm is not None:
        await ensure_player_tokens(uow, campaign, gm)


async def _load_token(
    uow: UnitOfWork, me: Participant, token_id: UUID
) -> tuple[MapToken, GameMap, Campaign]:
    token = await repo.get_token(uow.session, token_id, lock=True)
    gm = await repo.get_map(uow.session, token.map_id) if token else None
    campaign = await repo.get(uow.session, gm.campaign_id) if gm else None
    if token is None or campaign is None or campaign.room_id != me.room_id:
        raise NotFound("Token not found")
    if not is_dm(me) and not is_seen_by_players(token, gm):
        raise NotFound("Token not found")
    return token, gm, campaign


async def move_token(uow: UnitOfWork, me: Participant, token_id: UUID, x: int, y: int) -> TokenOut:
    token, gm, campaign = await _load_token(uow, me, token_id)
    room = await room_service.get_room_for(uow, me, campaign.room_id)
    room_service.ensure_writable(room)
    _check_bounds(gm, x, y)
    if not is_dm(me):
        room_service.ensure_playable(room)
        await _check_player_move(uow, me, token, gm, campaign, x, y)
    origin = (token.grid_x, token.grid_y)
    token.grid_x, token.grid_y = x, y
    await _emit_token(
        uow,
        campaign,
        gm,
        token,
        "token.moved",
        me,
        {"token_id": str(token.id), "from": list(origin), "to": [x, y]},
    )
    return token_view(token, is_dm(me))


async def _check_player_move(
    uow: UnitOfWork,
    me: Participant,
    token: MapToken,
    gm: GameMap,
    campaign: Campaign,
    x: int,
    y: int,
) -> None:
    character = (
        await characters_repo.get(uow.session, token.character_id) if token.character_id else None
    )
    if character is None or character.participant_id != me.id:
        raise Forbidden("You can only move your own character's token")
    if not gm.is_active or gm.map_type != MapType.EXPLORATION:
        raise Conflict("On a tactical map, move through combat actions")
    if await combats_repo.get_active(uow.session, campaign.id):
        raise Conflict("Combat is running; move through combat actions")
    if combat_rules.distance((token.grid_x, token.grid_y), (x, y)) > EXPLORATION_MAX_STEP:
        raise InvalidInput(f"You can move at most {EXPLORATION_MAX_STEP} cells at a time")
    if (x, y) not in _revealed(gm):
        raise InvalidInput("That area has not been revealed")
    others = await repo.list_tokens(uow.session, gm.id)
    if any(
        o.id != token.id and (o.grid_x, o.grid_y) == (x, y) and is_seen_by_players(o, gm)
        for o in others
    ):
        raise Conflict("That cell is occupied")


async def set_visibility(
    uow: UnitOfWork, me: Participant, token_id: UUID, visible: bool
) -> TokenOut:
    token, gm, campaign = await _load_token(uow, me, token_id)
    require_dm(me, campaign.room_id)
    if token.visible_to_players != visible:
        token.visible_to_players = visible
        shown = visible and is_seen_by_players(token, gm)
        # Revealing sends the token to everyone; hiding sends only its id.
        await uow.emit(
            campaign.room_id,
            me.id,
            "token.visibility_changed",
            {
                "map_id": str(gm.id),
                "token_id": str(token.id),
                "visible": visible,
                "token": token_view(token, False).model_dump(mode="json") if shown else None,
            },
            audience="room" if shown or not visible else "dm",
        )
    return token_view(token, True)


def enemy_stats(token: MapToken) -> EnemyStats:
    meta = token.token_metadata
    return EnemyStats(**{k: meta[k] for k in EnemyStats.model_fields})
