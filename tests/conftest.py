"""Pytest configuration and shared fixtures."""

import asyncio
import uuid
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.role import Role, RoleName

# Use an in-memory SQLite database for tests
TEST_DATABASE_URL = "sqlite+aiosqlite:///./test.db"


@pytest_asyncio.fixture(scope="session")
async def test_engine():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="session")
async def session_factory(test_engine):
    return async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture(autouse=True)
async def seed_roles(session_factory):
    """Ensure roles exist before each test."""
    async with session_factory() as session:
        from sqlalchemy import select
        for role_name in RoleName:
            result = await session.execute(select(Role).where(Role.name == role_name))
            if result.scalar_one_or_none() is None:
                session.add(Role(id=uuid.uuid4(), name=role_name))
        await session.commit()


@pytest_asyncio.fixture
async def db_session(session_factory) -> AsyncGenerator[AsyncSession, None]:
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def client(session_factory) -> AsyncGenerator[AsyncClient, None]:
    """HTTP client with DB dependency overridden to use the test DB."""

    async def override_get_db():
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


# ── Helper factories ───────────────────────────────────────────────────────

async def create_user_via_api(client: AsyncClient, email: str, password: str = "Password1", full_name: str = "Test User") -> dict:
    resp = await client.post("/api/v1/auth/register", json={"email": email, "password": password, "full_name": full_name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def login_via_api(client: AsyncClient, email: str, password: str = "Password1") -> str:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def promote_user(session_factory, user_id: str, role_name: RoleName) -> None:
    """Directly update a user's role in the test DB."""
    from sqlalchemy import select, update
    uid = uuid.UUID(user_id)  # SQLite UUID type requires a uuid.UUID object, not a plain string
    async with session_factory() as session:
        role_result = await session.execute(select(Role).where(Role.name == role_name))
        role = role_result.scalar_one()
        from app.models.user import User
        await session.execute(update(User).where(User.id == uid).values(role_id=role.id))
        await session.commit()
