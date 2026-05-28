"""User service — list users (ADMIN only)."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.user import User
from app.utils.pagination import paginate


async def list_users(db: AsyncSession, page: int = 1, size: int = 20) -> dict:
    """Return a paginated list of all users with their roles."""
    offset = (page - 1) * size

    count_result = await db.execute(select(func.count()).select_from(User))
    total = count_result.scalar_one()

    result = await db.execute(
        select(User)
        .options(selectinload(User.role))
        .order_by(User.created_at.desc())
        .offset(offset)
        .limit(size)
    )
    users = result.scalars().all()

    return paginate(list(users), total, page, size)
