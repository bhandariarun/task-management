"""FastAPI application factory."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import auth, tasks, users
from app.core.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan — startup and shutdown hooks."""
    # Startup: nothing extra needed; Alembic handles migrations
    yield
    # Shutdown: dispose of the engine connection pool
    from app.db.session import engine
    await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "A Task Management API with JWT Authentication and "
            "Role-Based Access Control (RBAC).\n\n"
            "## Roles\n"
            "- **ADMIN** — full access to all resources\n"
            "- **MANAGER** — can create and manage their own tasks\n"
            "- **USER** — can view and update status of assigned tasks\n\n"
            "## Authentication\n"
            "Use `/api/v1/auth/login` to obtain a Bearer token, then click "
            "**Authorize** above to authenticate all requests."
        ),
        contact={"name": "Task Management API"},
        license_info={"name": "MIT"},
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_tags=[
            {"name": "Authentication", "description": "Register and login endpoints"},
            {"name": "Users", "description": "User management (ADMIN only)"},
            {"name": "Tasks", "description": "Task CRUD and assignment"},
        ],
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Global exception handler — returns JSON for unhandled errors
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An unexpected error occurred. Please try again later."},
        )

    # Routers
    prefix = "/api/v1"
    app.include_router(auth.router, prefix=prefix)
    app.include_router(users.router, prefix=prefix)
    app.include_router(tasks.router, prefix=prefix)

    @app.get("/", tags=["Health"], summary="Health check")
    async def root() -> dict:
        return {
            "status": "ok",
            "app": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "docs": "/docs",
        }

    @app.get("/health", tags=["Health"], summary="Health check")
    async def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
