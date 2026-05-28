"""Task management routes — full CRUD + assign."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_role
from app.db.session import get_db
from app.models.role import RoleName
from app.models.task import TaskStatus
from app.models.user import User
from app.schemas.task import AssignRequest, PaginatedTasksOut, TaskCreate, TaskOut, TaskUpdate
from app.services import task_service

router = APIRouter(prefix="/tasks", tags=["Tasks"])

_admin_or_manager = require_role(RoleName.ADMIN, RoleName.MANAGER)
_admin_only = require_role(RoleName.ADMIN)


@router.post(
    "",
    response_model=TaskOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a task",
    description="Creates a new task. **ADMIN and MANAGER only.**",
)
async def create_task(
    payload: TaskCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_admin_or_manager),
) -> TaskOut:
    return await task_service.create_task(db, payload, current_user)


@router.get(
    "",
    response_model=PaginatedTasksOut,
    summary="List tasks",
    description=(
        "Returns tasks visible to the current user based on their role:\n"
        "- **ADMIN**: all tasks\n"
        "- **MANAGER**: tasks they created or are assigned to\n"
        "- **USER**: only tasks assigned to them"
    ),
)
async def list_tasks(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status: TaskStatus | None = Query(None, description="Filter by status"),
    assigned_to: uuid.UUID | None = Query(None, description="Filter by assignee UUID"),
    search: str | None = Query(None, description="Search in title or description"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PaginatedTasksOut:
    return await task_service.get_tasks(
        db,
        current_user,
        page=page,
        size=size,
        status=status,
        assigned_to=assigned_to,
        search=search,
    )


@router.get(
    "/{task_id}",
    response_model=TaskOut,
    summary="Get a single task",
    description="Retrieves a task by ID. Access is role-scoped.",
)
async def get_task(
    task_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TaskOut:
    return await task_service.get_task(db, task_id, current_user)


@router.patch(
    "/{task_id}",
    response_model=TaskOut,
    summary="Update a task",
    description=(
        "Updates a task. Permissions:\n"
        "- **ADMIN**: can update any field on any task\n"
        "- **MANAGER**: can update tasks they created or are assigned to\n"
        "- **USER**: can only update the `status` of their assigned tasks"
    ),
)
async def update_task(
    task_id: uuid.UUID,
    payload: TaskUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TaskOut:
    return await task_service.update_task(db, task_id, payload, current_user)


@router.delete(
    "/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a task",
    description="Permanently deletes a task. **ADMIN only.**",
)
async def delete_task(
    task_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_admin_only),
) -> None:
    await task_service.delete_task(db, task_id, current_user)


@router.post(
    "/{task_id}/assign",
    response_model=TaskOut,
    summary="Assign a task to a user",
    description="Assigns a task to any user. **ADMIN and MANAGER only.**",
)
async def assign_task(
    task_id: uuid.UUID,
    payload: AssignRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_admin_or_manager),
) -> TaskOut:
    return await task_service.assign_task(db, task_id, payload.user_id, current_user)
