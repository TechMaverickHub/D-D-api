"""Request-scoped dependencies: unit of work, current participant, rate limits."""

from collections.abc import AsyncIterator, Callable
from typing import Annotated

from fastapi import Depends, Request

from app.core.config import Settings
from app.core.exceptions import Unauthorized
from app.core.security import hash_secret
from app.db.uow import UnitOfWork
from app.models.participant import Participant
from app.repositories import rooms as rooms_repo


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


async def get_uow(request: Request) -> AsyncIterator[UnitOfWork]:
    async with request.app.state.session_factory() as session:
        yield UnitOfWork(session, request.app.state.publisher)  # rolls back unless committed


Uow = Annotated[UnitOfWork, Depends(get_uow)]
AppSettings = Annotated[Settings, Depends(get_settings_dep)]


async def get_optional_participant(
    request: Request, uow: Uow, settings: AppSettings
) -> Participant | None:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    digest = hash_secret(settings.app_secret_key.get_secret_value(), token.strip())
    return await rooms_repo.get_participant_by_token_hash(uow.session, digest)


async def get_current_participant(
    participant: Annotated[Participant | None, Depends(get_optional_participant)],
) -> Participant:
    if participant is None:  # one message for missing, unknown, left and malformed tokens
        raise Unauthorized("Missing or invalid credentials")
    return participant


Me = Annotated[Participant, Depends(get_current_participant)]
MaybeMe = Annotated[Participant | None, Depends(get_optional_participant)]


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def limit_by_ip(bucket: str, limit_attr: str, window_attr: str = "rate_window_seconds") -> Callable:
    async def dependency(request: Request, settings: AppSettings) -> None:
        request.app.state.rate_limiter.check(
            bucket,
            client_ip(request),
            getattr(settings, limit_attr),
            getattr(settings, window_attr),
        )

    return Depends(dependency)


def limit_by_participant(bucket: str, limit_attr: str) -> Callable:
    async def dependency(request: Request, me: Me, settings: AppSettings) -> None:
        request.app.state.rate_limiter.check(
            bucket, str(me.id), getattr(settings, limit_attr), settings.rate_window_seconds
        )

    return Depends(dependency)
