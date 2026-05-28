"""Reusable FastAPI dependencies for authentication and authorization."""

import uuid
from collections.abc import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import raise_forbidden, raise_unauthorized
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.role import RoleName
from app.models.user import User

bearer_scheme = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Validate the Bearer token and return the authenticated user."""
    token = credentials.credentials
    try:
        payload = decode_access_token(token)
        user_id_str: str | None = payload.get("sub")
        if user_id_str is None:
            raise_unauthorized("Token payload missing subject")
        user_id = uuid.UUID(user_id_str)  # cast string → UUID for SQLAlchemy
    except (JWTError, ValueError):
        raise_unauthorized("Invalid or expired token")

    result = await db.execute(
        select(User)
        .where(User.id == user_id)
        .options(selectinload(User.role))
    )
    user = result.scalar_one_or_none()

    if user is None:
        raise_unauthorized("User not found")
    if not user.is_active:
        raise_unauthorized("User account is inactive")

    return user


def require_role(*roles: RoleName) -> Callable:
    """Dependency factory: allow only users with one of the specified roles."""

    async def _check(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role.name not in roles:
            raise_forbidden(
                f"This action requires one of the following roles: "
                f"{', '.join(r.value for r in roles)}"
            )
        return current_user

    return _check
