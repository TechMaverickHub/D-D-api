"""App factory. Build with `uvicorn app.main:create_app --factory`."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, request_logger
from app.core.rate_limit import RateLimiter
from app.core.security import PinHasher
from app.db.session import make_engine, make_session_factory
from app.realtime.publisher import Publisher, build_publisher


def create_app(
    settings: Settings | None = None,
    *,
    session_factory: async_sessionmaker | None = None,
    publisher: Publisher | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging()
    engine = None
    if session_factory is None:
        engine = make_engine(settings)
        session_factory = make_session_factory(engine)
    publisher = publisher or build_publisher(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        await publisher.aclose()
        if engine is not None:
            await engine.dispose()

    app = FastAPI(
        title="Fantasy RPG API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.state.settings = settings
    app.state.session_factory = session_factory
    app.state.publisher = publisher
    app.state.rate_limiter = RateLimiter()
    app.state.pin_hasher = PinHasher(settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.middleware("http")(request_logger)
    register_exception_handlers(app)
    app.include_router(api_router, prefix="/api/v1")
    return app
