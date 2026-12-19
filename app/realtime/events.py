"""The event envelope sent to clients and the topics each audience listens on."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

Audience = Literal["room", "dm", "participants"]


@dataclass
class Envelope:
    event_id: UUID
    event_type: str
    room_id: UUID
    actor_id: UUID | None
    sequence: int
    timestamp: datetime
    payload: dict[str, Any]
    audience: Audience = "room"
    recipients: tuple[UUID, ...] = field(default_factory=tuple)

    def body(self) -> dict[str, Any]:
        """The client-visible JSON. The audience itself is routing, not content."""
        return {
            "event_id": str(self.event_id),
            "event_type": self.event_type,
            "room_id": str(self.room_id),
            "actor_id": str(self.actor_id) if self.actor_id else None,
            "sequence": self.sequence,
            "timestamp": self.timestamp.isoformat(),
            "payload": self.payload,
        }

    def topics(self) -> list[str]:
        base = f"room:{self.room_id}"
        if self.audience == "room":
            return [base]
        if self.audience == "dm":
            return [f"{base}:dm"]
        return [f"{base}:p:{pid}" for pid in self.recipients]
