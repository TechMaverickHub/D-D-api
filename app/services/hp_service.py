"""The only place a character's HP changes. Callers hold the row lock."""

from uuid import UUID

from app.core.exceptions import InvalidInput
from app.core.permissions import require_dm
from app.db.uow import UnitOfWork
from app.models.character import Character
from app.models.participant import Participant
from app.services import character_service, room_service


async def set_hp(
    uow: UnitOfWork, character: Character, new_hp: int, actor_id: UUID, reason: str
) -> Character:
    new_hp = max(0, min(new_hp, character.max_hp))
    before = character.current_hp
    if new_hp == before:
        return character
    character.current_hp = new_hp
    await uow.emit(
        character.room_id,
        actor_id,
        "character.hp_changed",
        {
            "character_id": str(character.id),
            "before": before,
            "after": new_hp,
            "max_hp": character.max_hp,
            "reason": reason,
        },
    )
    return character


async def _dm_character(uow: UnitOfWork, me: Participant, character_id: UUID) -> Character:
    character = await character_service.get_character(uow, me, character_id, lock=True)
    require_dm(me, character.room_id)
    room_service.ensure_writable(await room_service.get_room_for(uow, me, character.room_id))
    return character


async def damage(uow: UnitOfWork, me: Participant, character_id: UUID, amount: int) -> Character:
    character = await _dm_character(uow, me, character_id)
    return await set_hp(uow, character, character.current_hp - amount, me.id, "dm_damage")


async def heal(uow: UnitOfWork, me: Participant, character_id: UUID, amount: int) -> Character:
    character = await _dm_character(uow, me, character_id)
    return await set_hp(uow, character, character.current_hp + amount, me.id, "dm_heal")


async def adjust(
    uow: UnitOfWork,
    me: Participant,
    character_id: UUID,
    current_hp: int | None,
    max_hp: int | None,
) -> Character:
    if current_hp is None and max_hp is None:
        raise InvalidInput("Send current_hp, max_hp or both")
    character = await _dm_character(uow, me, character_id)
    if max_hp is not None:
        character.max_hp = max_hp
    target = character.current_hp if current_hp is None else current_hp
    if target > character.max_hp:
        raise InvalidInput("current_hp cannot exceed max_hp")
    before = character.current_hp
    character.current_hp = target
    await uow.emit(
        character.room_id,
        me.id,
        "character.hp_changed",
        {
            "character_id": str(character.id),
            "before": before,
            "after": target,
            "max_hp": character.max_hp,
            "reason": "dm_adjust",
        },
    )
    return character
