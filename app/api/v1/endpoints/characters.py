from uuid import UUID

from fastapi import APIRouter, status

from app.api.deps import Me, Uow
from app.schemas.character import CharacterCreate, CharacterOut, CharacterUpdate
from app.services import character_service as svc

router = APIRouter(tags=["characters"])


@router.post(
    "/rooms/{room_id}/characters",
    status_code=status.HTTP_201_CREATED,
    response_model=CharacterOut,
    summary="Create your character; stats, HP, armor and gear are generated",
)
async def create_character(room_id: UUID, body: CharacterCreate, me: Me, uow: Uow):
    out = CharacterOut.model_validate(await svc.create_character(uow, me, room_id, body))
    await uow.commit()
    return out


@router.get(
    "/rooms/{room_id}/characters",
    response_model=list[CharacterOut],
    summary="All characters in the room",
)
async def list_characters(room_id: UUID, me: Me, uow: Uow):
    return await svc.list_characters(uow, me, room_id)


@router.get("/characters/{character_id}", response_model=CharacterOut, summary="One character")
async def get_character(character_id: UUID, me: Me, uow: Uow):
    return await svc.get_character(uow, me, character_id)


@router.patch(
    "/characters/{character_id}",
    response_model=CharacterOut,
    summary="Edit name, background or appearance (owner or DM)",
)
async def update_character(character_id: UUID, body: CharacterUpdate, me: Me, uow: Uow):
    out = CharacterOut.model_validate(await svc.update_character(uow, me, character_id, body))
    await uow.commit()
    return out
