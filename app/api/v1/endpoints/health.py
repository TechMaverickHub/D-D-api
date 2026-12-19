from fastapi import APIRouter
from sqlalchemy import text

from app.api.deps import Uow
from app.core.exceptions import AppError

router = APIRouter(tags=["health"])


class DatabaseUnavailable(AppError):
    status_code, code = 503, "DATABASE_UNAVAILABLE"


@router.get("/health", summary="Liveness check")
async def health() -> dict:
    return {"status": "ok"}


@router.get("/health/ready", summary="Readiness check (database reachable)")
async def ready(uow: Uow) -> dict:
    try:
        await uow.session.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001 - any driver error means not ready
        raise DatabaseUnavailable("Database unreachable") from exc
    return {"status": "ok", "database": "ok"}
