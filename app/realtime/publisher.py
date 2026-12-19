"""Publishing to Supabase Realtime Broadcast. Realtime only notifies; the database is truth."""

import logging
from typing import Protocol

import httpx

from app.core.config import Settings
from app.realtime.events import Envelope

logger = logging.getLogger(__name__)


class Publisher(Protocol):
    async def publish(self, envelope: Envelope) -> None: ...

    async def aclose(self) -> None: ...


class NullPublisher:
    """Used when Supabase is not configured (local development)."""

    async def publish(self, envelope: Envelope) -> None:
        logger.debug("event %s not published (realtime not configured)", envelope.event_type)

    async def aclose(self) -> None:
        return None


class SupabasePublisher:
    """Server-side broadcast through the Realtime REST endpoint with the service-role key."""

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        key = settings.supabase_service_role_key.get_secret_value()
        self._client = client or httpx.AsyncClient(
            base_url=settings.supabase_url.rstrip("/"),
            headers={"apikey": key, "Authorization": f"Bearer {key}"},
            timeout=5.0,
        )

    async def publish(self, envelope: Envelope) -> None:
        private = envelope.audience != "room"
        messages = [
            {
                "topic": topic,
                "event": envelope.event_type,
                "payload": envelope.body(),
                "private": private,
            }
            for topic in envelope.topics()
        ]
        if not messages:
            return
        response = await self._client.post(
            "/realtime/v1/api/broadcast", json={"messages": messages}
        )
        response.raise_for_status()

    async def aclose(self) -> None:
        await self._client.aclose()


def build_publisher(settings: Settings) -> Publisher:
    return SupabasePublisher(settings) if settings.realtime_enabled else NullPublisher()
