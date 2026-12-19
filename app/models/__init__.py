"""Importing this package registers every table on `Base.metadata`."""

from app.models.campaign import Campaign
from app.models.character import Character
from app.models.chat_message import ChatMessage
from app.models.combat import Combat
from app.models.dice_roll import DiceRoll
from app.models.game_event import GameEvent
from app.models.map import GameMap, MapToken
from app.models.participant import Participant
from app.models.room import Room

__all__ = [
    "Campaign",
    "Character",
    "ChatMessage",
    "Combat",
    "DiceRoll",
    "GameEvent",
    "GameMap",
    "MapToken",
    "Participant",
    "Room",
]
