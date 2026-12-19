"""Server-side dice: parse, roll, persist, announce."""

from uuid import UUID

from app.core.exceptions import Forbidden, InvalidInput
from app.core.permissions import is_dm
from app.db.enums import DicePurpose
from app.db.uow import UnitOfWork
from app.models.dice_roll import DiceRoll
from app.models.participant import Participant
from app.repositories import dice as repo
from app.rules import dice_rules
from app.schemas.dice import DiceRollOut, DiceRollRequest
from app.services import character_service, room_service


async def record_roll(
    uow: UnitOfWork,
    room_id: UUID,
    participant_id: UUID,
    character_id: UUID | None,
    expression: str,
    purpose: DicePurpose,
    mode: dice_rules.Mode = "normal",
) -> DiceRoll:
    """Roll and persist. Used by the dice endpoint and by combat, so every roll is stored."""
    try:
        result = dice_rules.roll(dice_rules.parse(expression), mode)
    except dice_rules.DiceError as exc:
        raise InvalidInput(
            str(exc), details=[{"field": "expression", "message": str(exc)}]
        ) from exc
    roll = DiceRoll(
        room_id=room_id,
        participant_id=participant_id,
        character_id=character_id,
        dice_expression=result["expression"],
        result=result,
        purpose=purpose,
    )
    uow.session.add(roll)
    await uow.session.flush()
    await uow.emit(
        room_id,
        participant_id,
        "dice.rolled",
        {"roll": DiceRollOut.model_validate(roll).model_dump(mode="json")},
        durable=False,
    )
    return roll


async def roll_dice(
    uow: UnitOfWork, me: Participant, room_id: UUID, data: DiceRollRequest
) -> DiceRoll:
    room = await room_service.get_room_for(uow, me, room_id)
    room_service.ensure_writable(room)
    if data.character_id is not None:
        character = await character_service.get_character(uow, me, data.character_id)
        if character.participant_id != me.id and not is_dm(me):
            raise Forbidden("You can only roll for your own character")
    mode = dice_rules.resolve_mode(data.advantage, data.disadvantage)
    return await record_roll(
        uow, room_id, me.id, data.character_id, data.expression, data.purpose, mode
    )


async def history(
    uow: UnitOfWork, me: Participant, room_id: UUID, *, limit: int, offset: int
) -> list[DiceRoll]:
    await room_service.get_room_for(uow, me, room_id)
    return await repo.history(uow.session, room_id, limit=limit, offset=offset)
