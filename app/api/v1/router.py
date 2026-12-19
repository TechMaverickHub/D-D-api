from fastapi import APIRouter

from app.api.v1.endpoints import campaigns, characters, chat, combat, dice, dm, health, rooms

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(rooms.router)
api_router.include_router(characters.router)
api_router.include_router(dice.router)
api_router.include_router(campaigns.router)
api_router.include_router(combat.router)
api_router.include_router(dm.router)
api_router.include_router(chat.router)
