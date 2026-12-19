"""Character creation and sheets."""

from uuid import UUID

from app.core.exceptions import Conflict, Forbidden, NotFound
from app.core.permissions import is_dm
from app.db.uow import UnitOfWork
from app.models.character import Character
from app.models.participant import Participant
from app.repositories import characters as repo
from app.rules import character_rules
from app.schemas.character import CharacterCreate, CharacterOut, CharacterUpdate
from app.services import map_service, room_service


async def create_character(
    uow: UnitOfWork, me: Participant, room_id: UUID, data: CharacterCreate
) -> Character:
    room = await room_service.get_room_for(uow, me, room_id)
    room_service.ensure_writable(room)
    if is_dm(me):
        raise Forbidden("The DM does not play a character")
    if await repo.get_for_participant(uow.session, me.id):
        raise Conflict("You already have a character in this room")
    sheet = character_rules.generate(data.species, data.character_class)
    character = Character(
        room_id=room_id,
        participant_id=me.id,
        name=data.name,
        species=data.species.value,
        character_class=data.character_class.value,
        background=data.background,
        appearance=data.appearance,
        level=1,
        current_hp=sheet["max_hp"],
        **sheet,
    )
    uow.session.add(character)
    await uow.session.flush()
    await uow.emit(
        room_id,
        me.id,
        "character.created",
        {"character": CharacterOut.model_validate(character).model_dump(mode="json")},
    )
    await map_service.on_character_created(uow, character)
    return character


async def list_characters(uow: UnitOfWork, me: Participant, room_id: UUID) -> list[Character]:
    await room_service.get_room_for(uow, me, room_id)
    return await repo.list_for_room(uow.session, room_id)


async def get_character(
    uow: UnitOfWork, me: Participant, character_id: UUID, *, lock: bool = False
) -> Character:
    """A character from another room is reported as missing, not forbidden."""
    character = await repo.get(uow.session, character_id, lock=lock)
    if character is None or character.room_id != me.room_id:
        raise NotFound("Character not found")
    return character


async def update_character(
    uow: UnitOfWork, me: Participant, character_id: UUID, data: CharacterUpdate
) -> Character:
    character = await get_character(uow, me, character_id)
    if character.participant_id != me.id and not is_dm(me):
        raise Forbidden("This is not your character")
    room_service.ensure_writable(await room_service.get_room_for(uow, me, me.room_id))
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in changes.items():
        setattr(character, field, value)
    if changes:
        await uow.emit(
            character.room_id,
            me.id,
            "character.updated",
            {"character_id": str(character.id), "fields": sorted(changes)},
        )
    return character
