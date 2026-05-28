"""User management routes — /users (ADMIN only)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_role
from app.db.session import get_db
from app.models.role import RoleName
from app.schemas.user import PaginatedUsersOut
from app.services import user_service

router = APIRouter(prefix="/users", tags=["Users"])

_admin_only = require_role(RoleName.ADMIN)


@router.get(
    "",
    response_model=PaginatedUsersOut,
    summary="List all users",
    description="Returns a paginated list of all users. **ADMIN only.**",
)
async def list_users(
    page: int = Query(1, ge=1, description="Page number"),
    size: int = Query(20, ge=1, le=100, description="Items per page"),
    db: AsyncSession = Depends(get_db),
    _: object = Depends(_admin_only),
) -> PaginatedUsersOut:
    result = await user_service.list_users(db, page=page, size=size)
    return result
