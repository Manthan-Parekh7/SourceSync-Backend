"""SourceSync — GitHub repository monitoring and event synchronization service."""

from __future__ import annotations

from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import activity_routes, github_auth_routes, repo_routes, webhook_routes, session_routes
from app.core.config import get_settings
from app.core.logging import setup_logging, get_logger
from app.db.base import Base
from app.db.session import engine

settings = get_settings()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan — startup / shutdown hooks."""
    # ── Startup ──────────────────────────────────────────────────
    setup_logging(
        log_level="DEBUG" if settings.debug else "INFO",
        json_output=settings.app_env == "production",
    )
    logger.info(
        "sourcesync_starting",
        env=settings.app_env,
        version=settings.app_version,
    )

    # Create tables (use Alembic in production)
    Base.metadata.create_all(bind=engine)

    yield

    # ── Shutdown ─────────────────────────────────────────────────
    logger.info("sourcesync_shutting_down")


def create_app() -> FastAPI:
    """Application factory."""
    env = (settings.app_env or "development").strip().lower()
    # Only expose docs/openapi when running locally
    is_local = env == "local"

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "GitHub repository monitoring and event synchronization service "
            "for the SourceNode platform."
        ),
        docs_url="/docs" if is_local else None,
        redoc_url="/redoc" if is_local else None,
        openapi_url="/openapi.json" if is_local else None,
        lifespan=lifespan,
    )

    # ── Middleware ────────────────────────────────────────────────
    cors_origins = settings.cors_allowed_origins or (["*"] if is_local else [])
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Routes ──────────────────────────────────────────────────
    # GitHub App API routes
    app.include_router(github_auth_routes.router)
    app.include_router(session_routes.router)
    app.include_router(repo_routes.router)
    app.include_router(webhook_routes.router)
    app.include_router(activity_routes.router)

    # ── Health check ─────────────────────────────────────────────
    @app.get("/health", tags=["Health"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": settings.app_name}

    return app


app = create_app()
