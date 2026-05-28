"""Authentication service — register and login business logic."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import raise_conflict, raise_unauthorized
from app.core.security import create_access_token, hash_password, verify_password
from app.models.role import Role, RoleName
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.core.config import settings


async def _get_default_role(db: AsyncSession) -> Role:
    result = await db.execute(select(Role).where(Role.name == RoleName.USER))
    role = result.scalar_one_or_none()
    if role is None:
        raise RuntimeError("Default USER role not found — run migrations first.")
    return role


async def register_user(db: AsyncSession, data: RegisterRequest) -> User:
    """Create a new user with the default USER role."""
    # Check for duplicate email
    existing = await db.execute(select(User).where(User.email == data.email))
    if existing.scalar_one_or_none():
        raise_conflict(f"A user with email '{data.email}' already exists.")

    default_role = await _get_default_role(db)

    user = User(
        email=data.email,
        hashed_password=hash_password(data.password),
        full_name=data.full_name,
        role_id=default_role.id,
    )
    db.add(user)
    await db.flush()  # get the generated id without committing

    # Reload with relationships for response
    await db.refresh(user, attribute_names=["role"])
    return user


async def login_user(db: AsyncSession, data: LoginRequest) -> TokenResponse:
    """Validate credentials and return a JWT token."""
    result = await db.execute(
        select(User)
        .where(User.email == data.email)
        .options(selectinload(User.role))
    )
    user = result.scalar_one_or_none()

    if user is None or not verify_password(data.password, user.hashed_password):
        raise_unauthorized("Incorrect email or password")

    if not user.is_active:
        raise_unauthorized("User account is inactive")

    token = create_access_token({"sub": str(user.id), "role": user.role.name})
    return TokenResponse(
        access_token=token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
