"""Turn-based combat: initiative, turn ownership, move, attack, defend, end turn.

The combat row is locked (`FOR UPDATE`) for every action, so two requests for the same turn
cannot both pass the checks. HP changes go through `hp_service.set_hp`.
"""

from dataclasses import dataclass
from uuid import UUID

from app.core.exceptions import Conflict, Forbidden, InvalidInput, NotFound
from app.core.permissions import is_dm, require_dm
from app.db.base import utcnow
from app.db.enums import CombatStatus, DicePurpose, MapType, MessageType, RoomStatus, TokenType
from app.db.uow import UnitOfWork
from app.models.campaign import Campaign
from app.models.combat import Combat
from app.models.map import GameMap, MapToken
from app.models.participant import Participant
from app.models.room import Room
from app.repositories import campaigns as campaigns_repo
from app.repositories import characters as characters_repo
from app.repositories import combats as repo
from app.rules import character_rules, combat_rules, map_rules
from app.schemas.combat import (
    ActionOut,
    AttackRequest,
    CombatantOut,
    CombatOut,
    Hp,
    MoveRequest,
)
from app.services import chat_service, dice_service, hp_service, map_service, room_service


@dataclass
class Turn:
    """Everything an action needs, loaded and locked once."""

    combat: Combat
    campaign: Campaign
    room: Room
    gm: GameMap
    entries: list[dict]
    entry: dict
    token: MapToken


# --- views -----------------------------------------------------------------------------------


def _speed(token: MapToken | None) -> int:
    if token is not None and token.token_type == TokenType.ENEMY:
        return token.token_metadata.get("speed", combat_rules.DEFAULT_SPEED)
    return combat_rules.DEFAULT_SPEED


async def build_view(uow: UnitOfWork, combat: Combat, *, dm: bool) -> CombatOut:
    """`dm=False` is also what gets broadcast: hidden enemies and enemy HP stay out of it."""
    campaign = await campaigns_repo.get(uow.session, combat.campaign_id)
    gm = await campaigns_repo.get_map(uow.session, combat.map_id)
    tokens = {str(t.id): t for t in await campaigns_repo.list_tokens(uow.session, gm.id)}
    chars = {
        str(c.id): c for c in await characters_repo.list_for_room(uow.session, campaign.room_id)
    }
    order: list[CombatantOut] = []
    active_id = combat.initiative_order[combat.current_turn_index]["token_id"]
    shown_active = None
    for index, e in enumerate(combat.initiative_order):
        token = tokens.get(e["token_id"])
        if token is None or (not dm and not map_service.is_seen_by_players(token, gm)):
            continue
        if e["kind"] == "player":
            c = chars[e["character_id"]]
            hp, status = (
                Hp(current=c.current_hp, max=c.max_hp),
                (
                    "down"
                    if c.current_hp <= 0
                    else combat_rules.health_status(c.current_hp, c.max_hp)
                ),
            )
        else:
            meta = token.token_metadata
            status = combat_rules.health_status(meta["hp"], meta["max_hp"])
            hp = Hp(current=meta["hp"], max=meta["max_hp"]) if dm else None
        is_active = index == combat.current_turn_index
        shown_active = token.id if is_active else shown_active
        order.append(
            CombatantOut(
                token_id=token.id,
                kind=e["kind"],
                character_id=e["character_id"] and UUID(e["character_id"]),
                name=e["name"],
                initiative=e["initiative"],
                defending=e["defending"],
                status=status,
                hp=hp,
                is_active=is_active,
            )
        )
    used = combat.turn_state.get("movement_used", 0)
    speed = _speed(tokens.get(active_id))
    return CombatOut(
        id=combat.id,
        campaign_id=combat.campaign_id,
        map_id=combat.map_id,
        status=combat.status,
        round_number=combat.round_number,
        current_turn_index=combat.current_turn_index,
        active_token_id=shown_active,
        order=order,
        movement_used=used,
        movement_left=max(0, speed - used),
        action_used=combat.turn_state.get("action_used", False),
        outcome=combat.turn_state.get("outcome"),
        started_at=combat.started_at,
        completed_at=combat.completed_at,
    )


async def current(uow: UnitOfWork, me: Participant, room_id: UUID) -> CombatOut:
    await room_service.get_room_for(uow, me, room_id)
    campaign = await campaigns_repo.get_by_room(uow.session, room_id)
    combat = await repo.get_active(uow.session, campaign.id) if campaign else None
    if combat is None:
        raise NotFound("No combat is running")
    return await build_view(uow, combat, dm=is_dm(me))


# --- start / end -----------------------------------------------------------------------------


def _bonus_expression(bonus: int) -> str:
    return combat_rules.with_modifier("1d20", bonus)


async def start(uow: UnitOfWork, me: Participant, room_id: UUID) -> CombatOut:
    require_dm(me, room_id)
    room = await room_service.get_room_for(uow, me, room_id, lock=True)
    if room.status != RoomStatus.ACTIVE:
        raise Conflict("Combat can only start in an active session")
    campaign = await campaigns_repo.get_by_room(uow.session, room_id)
    gm = await campaigns_repo.get_map(uow.session, campaign.current_map_id) if campaign else None
    if gm is None or gm.map_type != MapType.TACTICAL:
        raise Conflict("Combat needs the current map to be a tactical map")
    if await repo.get_active(uow.session, campaign.id, lock=True):
        raise Conflict("A combat is already running")
    entries = await _roll_initiative(uow, me, room_id, gm)
    combat = Combat(
        campaign_id=campaign.id,
        map_id=gm.id,
        status=CombatStatus.ACTIVE,
        current_turn_index=0,
        round_number=1,
        initiative_order=entries,
        turn_state={"movement_used": 0, "action_used": False},
        started_at=utcnow(),
    )
    uow.session.add(combat)
    await uow.session.flush()
    view = await build_view(uow, combat, dm=False)
    await uow.emit(room_id, me.id, "combat.started", view.model_dump(mode="json"))
    await uow.emit(room_id, me.id, "combat.turn_changed", _turn_payload(combat, view))
    await chat_service.post_server_message(
        uow, room_id, MessageType.SYSTEM, "Combat begins! Roll for initiative."
    )
    return await build_view(uow, combat, dm=True)


async def _roll_initiative(
    uow: UnitOfWork, me: Participant, room_id: UUID, gm: GameMap
) -> list[dict]:
    chars = {c.id: c for c in await characters_repo.list_for_room(uow.session, room_id)}
    entries: list[dict] = []
    for token in await campaigns_repo.list_tokens(uow.session, gm.id):
        if token.token_type == TokenType.PLAYER and token.character_id in chars:
            c = chars[token.character_id]
            if c.current_hp <= 0:
                continue
            bonus, roller, kind = (
                character_rules.modifier(c.stats["dex"]),
                c.participant_id,
                "player",
            )
        elif token.token_type == TokenType.ENEMY and not token.token_metadata.get("defeated"):
            bonus, roller, kind = token.token_metadata.get("initiative_bonus", 0), me.id, "enemy"
        else:
            continue
        roll = await dice_service.record_roll(
            uow,
            room_id,
            roller,
            token.character_id,
            _bonus_expression(bonus),
            DicePurpose.INITIATIVE,
        )
        entries.append(
            {
                "token_id": str(token.id),
                "kind": kind,
                "name": token.name,
                "bonus": bonus,
                "character_id": str(token.character_id) if token.character_id else None,
                "initiative": roll.result["total"],
                "roll_id": str(roll.id),
                "defending": False,
            }
        )
    if not any(e["kind"] == "player" for e in entries) or not any(
        e["kind"] == "enemy" for e in entries
    ):
        raise Conflict("Combat needs at least one standing player and one enemy on the map")
    return combat_rules.sort_initiative(entries)


async def _finish(
    uow: UnitOfWork, combat: Combat, room_id: UUID, actor_id: UUID | None, outcome: str
) -> None:
    combat.status = CombatStatus.COMPLETED
    combat.completed_at = utcnow()
    combat.turn_state = {**combat.turn_state, "outcome": outcome}
    await uow.emit(
        room_id, actor_id, "combat.ended", {"combat_id": str(combat.id), "outcome": outcome}
    )
    await chat_service.post_server_message(
        uow, room_id, MessageType.SYSTEM, f"Combat ended: {outcome.replace('_', ' ')}."
    )


async def end(uow: UnitOfWork, me: Participant, combat_id: UUID) -> CombatOut:
    combat = await repo.get(uow.session, combat_id, lock=True)
    campaign = await campaigns_repo.get(uow.session, combat.campaign_id) if combat else None
    if combat is None or campaign is None or campaign.room_id != me.room_id:
        raise NotFound("Combat not found")
    require_dm(me, campaign.room_id)
    if combat.status != CombatStatus.ACTIVE:
        raise Conflict("Combat is already over")
    await _finish(uow, combat, campaign.room_id, me.id, "ended_by_dm")
    return await build_view(uow, combat, dm=True)


async def close_active_combat(uow: UnitOfWork, room_id: UUID, actor_id: UUID, outcome: str) -> None:
    campaign = await campaigns_repo.get_by_room(uow.session, room_id)
    combat = await repo.get_active(uow.session, campaign.id, lock=True) if campaign else None
    if combat is not None:
        await _finish(uow, combat, room_id, actor_id, outcome)


# --- turns -----------------------------------------------------------------------------------


async def _load_turn(uow: UnitOfWork, me: Participant, combat_id: UUID) -> Turn:
    combat = await repo.get(uow.session, combat_id, lock=True)
    campaign = await campaigns_repo.get(uow.session, combat.campaign_id) if combat else None
    if combat is None or campaign is None or campaign.room_id != me.room_id:
        raise NotFound("Combat not found")
    room = await room_service.get_room_for(uow, me, campaign.room_id)
    room_service.ensure_writable(room)
    if combat.status != CombatStatus.ACTIVE:
        raise Conflict("Combat is over")
    entries = [dict(e) for e in combat.initiative_order]
    entry = entries[combat.current_turn_index]
    token = await campaigns_repo.get_token(uow.session, UUID(entry["token_id"]), lock=True)
    gm = await campaigns_repo.get_map(uow.session, combat.map_id)
    turn = Turn(combat, campaign, room, gm, entries, entry, token)
    await _authorize(uow, me, turn)
    return turn


async def _authorize(uow: UnitOfWork, me: Participant, turn: Turn) -> None:
    """The DM may act for anyone; a player only for their own combatant, on their own turn."""
    if is_dm(me):
        return
    room_service.ensure_playable(turn.room)
    if turn.entry["kind"] == "player":
        character = await characters_repo.get(uow.session, UUID(turn.entry["character_id"]))
        if character is not None and character.participant_id == me.id:
            return
    raise Forbidden("It is not your turn")


def _turn_payload(combat: Combat, view: CombatOut) -> dict:
    return {
        "combat_id": str(combat.id),
        "round": combat.round_number,
        "index": combat.current_turn_index,
        "active_token_id": str(view.active_token_id) if view.active_token_id else None,
    }


async def _down_tokens(uow: UnitOfWork, turn: Turn) -> set[str]:
    chars = {str(c.id): c for c in await characters_repo.list_for_room(uow.session, turn.room.id)}
    tokens = {str(t.id): t for t in await campaigns_repo.list_tokens(uow.session, turn.gm.id)}
    down = set()
    for e in turn.entries:
        if e["kind"] == "player":
            if chars[e["character_id"]].current_hp <= 0:
                down.add(e["token_id"])
        elif tokens[e["token_id"]].token_metadata.get("defeated"):
            down.add(e["token_id"])
    return down


async def _outcome(uow: UnitOfWork, turn: Turn) -> str | None:
    down = await _down_tokens(uow, turn)
    sides = {
        k: [e for e in turn.entries if e["kind"] == k and e["token_id"] not in down]
        for k in ("player", "enemy")
    }
    if not sides["enemy"]:
        return "victory"
    return None if sides["player"] else "defeat"


async def _advance(uow: UnitOfWork, me: Participant, turn: Turn) -> None:
    down = await _down_tokens(uow, turn)
    step = combat_rules.next_turn(
        len(turn.entries),
        turn.combat.current_turn_index,
        lambda i: turn.entries[i]["token_id"] in down,
    )
    if step is None:
        await _finish(uow, turn.combat, turn.room.id, me.id, "stalemate")
        return
    index, wrapped = step
    combat = turn.combat
    turn.entries[index]["defending"] = False  # a defence lasts until your next turn begins
    combat.initiative_order = turn.entries
    combat.current_turn_index = index
    combat.round_number += 1 if wrapped else 0
    combat.turn_state = {"movement_used": 0, "action_used": False}
    view = await build_view(uow, combat, dm=False)
    await uow.emit(turn.room.id, me.id, "combat.turn_changed", _turn_payload(combat, view))


async def _announce(
    uow: UnitOfWork, me: Participant, turn: Turn, tokens: list[MapToken], payload: dict
) -> None:
    """Room-wide unless a hidden token is involved; then only the DM hears of it."""
    public = all(map_service.is_seen_by_players(t, turn.gm) for t in tokens)
    await uow.emit(
        turn.room.id, me.id, "combat.action", payload, audience="room" if public else "dm"
    )


async def _reply(uow: UnitOfWork, me: Participant, turn: Turn, result: dict) -> ActionOut:
    return ActionOut(combat=await build_view(uow, turn.combat, dm=is_dm(me)), result=result)


async def end_turn(uow: UnitOfWork, me: Participant, combat_id: UUID) -> ActionOut:
    turn = await _load_turn(uow, me, combat_id)
    await _announce(
        uow,
        me,
        turn,
        [turn.token],
        {
            "combat_id": str(turn.combat.id),
            "action": "end_turn",
            "actor_token_id": str(turn.token.id),
        },
    )
    await _advance(uow, me, turn)
    return await _reply(uow, me, turn, {"action": "end_turn"})


async def defend(uow: UnitOfWork, me: Participant, combat_id: UUID) -> ActionOut:
    turn = await _load_turn(uow, me, combat_id)
    _require_action(turn)
    turn.entry["defending"] = True
    turn.combat.initiative_order = turn.entries
    turn.combat.turn_state = {**turn.combat.turn_state, "action_used": True}
    result = {
        "action": "defend",
        "actor_token_id": str(turn.token.id),
        "armor_bonus": combat_rules.DEFEND_BONUS,
    }
    await _announce(uow, me, turn, [turn.token], {"combat_id": str(turn.combat.id), **result})
    return await _reply(uow, me, turn, result)


def _require_action(turn: Turn) -> None:
    if turn.combat.turn_state.get("action_used"):
        raise Conflict("You already used your action this turn")


async def move(uow: UnitOfWork, me: Participant, combat_id: UUID, data: MoveRequest) -> ActionOut:
    turn = await _load_turn(uow, me, combat_id)
    gm, token = turn.gm, turn.token
    if not map_rules.in_bounds(data.grid_x, data.grid_y, gm.grid_width, gm.grid_height):
        raise InvalidInput("Position is outside the map")
    origin, target = (token.grid_x, token.grid_y), (data.grid_x, data.grid_y)
    cost = combat_rules.distance(origin, target)
    used = turn.combat.turn_state.get("movement_used", 0)
    if cost == 0:
        raise InvalidInput("You are already there")
    if used + cost > _speed(token):
        raise InvalidInput(f"Not enough movement: {max(0, _speed(token) - used)} cells left")
    for other in await campaigns_repo.list_tokens(uow.session, gm.id):
        defeated = other.token_metadata.get("defeated")
        if other.id != token.id and (other.grid_x, other.grid_y) == target and not defeated:
            raise Conflict("That cell is occupied")
    token.grid_x, token.grid_y = target
    turn.combat.turn_state = {**turn.combat.turn_state, "movement_used": used + cost}
    await map_service.emit_token(
        uow,
        turn.campaign,
        gm,
        token,
        "token.moved",
        me,
        {"token_id": str(token.id), "from": list(origin), "to": list(target)},
    )
    result = {
        "action": "move",
        "actor_token_id": str(token.id),
        "from": list(origin),
        "to": list(target),
        "cost": cost,
        "movement_left": _speed(token) - used - cost,
    }
    await _announce(uow, me, turn, [token], {"combat_id": str(turn.combat.id), **result})
    return await _reply(uow, me, turn, result)


# --- attack ----------------------------------------------------------------------------------


async def attack(
    uow: UnitOfWork, me: Participant, combat_id: UUID, data: AttackRequest
) -> ActionOut:
    turn = await _load_turn(uow, me, combat_id)
    if data.override is not None and not is_dm(me):
        raise Forbidden("Only the DM can override an outcome")
    _require_action(turn)
    target_entry, target = await _pick_target(uow, me, turn, data.target_token_id)
    profile, roller_character = await _attacker_profile(uow, turn)
    if (
        combat_rules.distance(
            (turn.token.grid_x, turn.token.grid_y), (target.grid_x, target.grid_y)
        )
        > profile.range
    ):
        raise InvalidInput("Target out of range")
    armor = await _armor(uow, target_entry, target) + (
        combat_rules.DEFEND_BONUS if target_entry["defending"] else 0
    )
    attack_roll = await dice_service.record_roll(
        uow,
        turn.room.id,
        me.id,
        roller_character,
        _bonus_expression(profile.bonus),
        DicePurpose.ATTACK,
    )
    outcome = combat_rules.resolve_attack(
        attack_roll.result["dice"][0], attack_roll.result["total"], armor
    )
    outcome = _apply_override(outcome, data)
    damage, damage_roll_id = await _roll_damage(
        uow, me, turn, profile, outcome, roller_character, data
    )
    status = await _apply_damage(uow, me, target_entry, target, damage)
    turn.combat.turn_state = {**turn.combat.turn_state, "action_used": True}
    result = {
        "action": "attack",
        "actor_token_id": str(turn.token.id),
        "target_token_id": str(target.id),
        "outcome": outcome,
        "natural": attack_roll.result["dice"][0],
        "attack_total": attack_roll.result["total"],
        "damage": damage,
        "attack_roll_id": str(attack_roll.id),
        "damage_roll_id": damage_roll_id,
        "target_status": status,
        "overridden": data.override is not None,
    }
    await _announce(
        uow, me, turn, [turn.token, target], {"combat_id": str(turn.combat.id), **result}
    )
    final = await _outcome(uow, turn)
    if final:
        await _finish(uow, turn.combat, turn.room.id, me.id, final)
    return await _reply(uow, me, turn, result)


async def _pick_target(
    uow: UnitOfWork, me: Participant, turn: Turn, token_id: UUID
) -> tuple[dict, MapToken]:
    entry = next((e for e in turn.entries if e["token_id"] == str(token_id)), None)
    if entry is None or entry["kind"] == turn.entry["kind"]:
        raise InvalidInput("Invalid target")
    token = await campaigns_repo.get_token(uow.session, token_id, lock=True)
    if token is None or (not is_dm(me) and not map_service.is_seen_by_players(token, turn.gm)):
        raise InvalidInput("Invalid target")
    if str(token.id) in await _down_tokens(uow, turn):
        raise InvalidInput("That target is already down")
    return entry, token


async def _attacker_profile(
    uow: UnitOfWork, turn: Turn
) -> tuple[combat_rules.AttackProfile, UUID | None]:
    if turn.entry["kind"] == "enemy":
        return combat_rules.enemy_profile(turn.token.token_metadata), None
    character = await characters_repo.get(uow.session, UUID(turn.entry["character_id"]))
    return combat_rules.player_profile(character.character_class, character.stats), character.id


async def _armor(uow: UnitOfWork, entry: dict, token: MapToken) -> int:
    if entry["kind"] == "enemy":
        return token.token_metadata["armor"]
    return (await characters_repo.get(uow.session, UUID(entry["character_id"]))).armor


def _apply_override(outcome: str, data: AttackRequest) -> str:
    forced = data.override.hit if data.override else None
    if forced is None:
        return outcome
    if not forced:
        return "miss"
    return outcome if outcome == "crit" else "hit"


async def _roll_damage(
    uow: UnitOfWork,
    me: Participant,
    turn: Turn,
    profile: combat_rules.AttackProfile,
    outcome: str,
    character_id: UUID | None,
    data: AttackRequest,
) -> tuple[int, str | None]:
    if outcome == "miss":
        return 0, None
    if data.override is not None and data.override.damage is not None:
        return data.override.damage, None
    expression = (
        profile.damage if outcome == "hit" else combat_rules.crit_expression(profile.damage)
    )
    roll = await dice_service.record_roll(
        uow, turn.room.id, me.id, character_id, expression, DicePurpose.DAMAGE
    )
    return max(1, roll.result["total"]), str(roll.id)


async def _apply_damage(
    uow: UnitOfWork, me: Participant, entry: dict, token: MapToken, damage: int
) -> str:
    if entry["kind"] == "player":
        character = await characters_repo.get(uow.session, UUID(entry["character_id"]), lock=True)
        await hp_service.set_hp(uow, character, character.current_hp - damage, me.id, "combat")
        return (
            "down"
            if character.current_hp <= 0
            else combat_rules.health_status(character.current_hp, character.max_hp)
        )
    meta = dict(token.token_metadata)
    meta["hp"] = max(0, meta["hp"] - damage)
    meta["defeated"] = meta["hp"] <= 0
    token.token_metadata = meta
    return combat_rules.health_status(meta["hp"], meta["max_hp"])
