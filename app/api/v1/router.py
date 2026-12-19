from fastapi import APIRouter

from app.api.v1.endpoints import characters, dice, health, rooms

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(rooms.router)
api_router.include_router(characters.router)
api_router.include_router(dice.router)
