from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import Visibility
from app.models.chat_message import ChatMessage


async def visible_messages(
    session: AsyncSession,
    room_id: UUID,
    viewer_id: UUID,
    viewer_is_dm: bool,
    *,
    limit: int,
    before: datetime | None,
) -> list[ChatMessage]:
    """Shared messages, DM-only messages the viewer sent (or any, for the DM), and private
    messages the viewer sent or received. The DM does not read other people's private chat."""
    dm_only = ChatMessage.visibility == Visibility.DM_ONLY
    private = ChatMessage.visibility == Visibility.PRIVATE
    mine = or_(ChatMessage.participant_id == viewer_id, ChatMessage.recipient_id == viewer_id)
    allowed = or_(
        ChatMessage.visibility == Visibility.SHARED,
        and_(dm_only, or_(viewer_is_dm, ChatMessage.participant_id == viewer_id)),
        and_(private, mine),
    )
    stmt = select(ChatMessage).where(ChatMessage.room_id == room_id, allowed)
    if before is not None:
        stmt = stmt.where(ChatMessage.created_at < before)
    stmt = stmt.order_by(ChatMessage.created_at.desc(), ChatMessage.id).limit(limit)
    return list(reversed(list((await session.execute(stmt)).scalars())))
