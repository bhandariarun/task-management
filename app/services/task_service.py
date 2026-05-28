"""Task service — CRUD with role-based scoping and status workflow validation."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import raise_forbidden, raise_not_found, raise_unprocessable
from app.models.role import RoleName
from app.models.task import Task, TaskStatus
from app.models.user import User
from app.schemas.task import TaskCreate, TaskUpdate
from app.utils.pagination import paginate

# Status transition rules: COMPLETED → PENDING is illegal
INVALID_TRANSITIONS: dict[TaskStatus, set[TaskStatus]] = {
    TaskStatus.COMPLETED: {TaskStatus.PENDING},
}


def _assert_status_transition(current: TaskStatus, requested: TaskStatus) -> None:
    """Raise 422 if the requested status transition is not allowed."""
    blocked = INVALID_TRANSITIONS.get(current, set())
    if requested in blocked:
        raise_unprocessable(
            f"Cannot move a task from '{current}' back to '{requested}'."
        )


def _scoped_query(stmt, current_user: User):
    """Apply role-based filtering to a task SELECT statement."""
    role = current_user.role.name
    if role == RoleName.ADMIN:
        return stmt  # sees everything
    if role == RoleName.MANAGER:
        return stmt.where(
            or_(
                Task.created_by == current_user.id,
                Task.assigned_to == current_user.id,
            )
        )
    # USER: only assigned tasks
    return stmt.where(Task.assigned_to == current_user.id)


async def create_task(db: AsyncSession, data: TaskCreate, current_user: User) -> Task:
    """Create a new task. Only ADMIN and MANAGER may call this."""
    # Validate assignee exists if provided
    if data.assigned_to:
        assignee_result = await db.execute(select(User).where(User.id == data.assigned_to))
        if assignee_result.scalar_one_or_none() is None:
            raise_not_found("Assignee user")

    task = Task(
        title=data.title,
        description=data.description,
        due_date=data.due_date,
        assigned_to=data.assigned_to,
        created_by=current_user.id,
        status=TaskStatus.PENDING,
    )
    db.add(task)
    await db.flush()
    await db.refresh(task, attribute_names=["assignee", "creator"])
    return task


async def get_tasks(
    db: AsyncSession,
    current_user: User,
    page: int = 1,
    size: int = 20,
    status: TaskStatus | None = None,
    assigned_to: uuid.UUID | None = None,
    search: str | None = None,
) -> dict:
    """Return a paginated, role-scoped list of tasks with optional filters."""
    base_stmt = (
        select(Task)
        .options(selectinload(Task.assignee), selectinload(Task.creator))
    )
    base_stmt = _scoped_query(base_stmt, current_user)

    if status:
        base_stmt = base_stmt.where(Task.status == status)
    if assigned_to:
        base_stmt = base_stmt.where(Task.assigned_to == assigned_to)
    if search:
        pattern = f"%{search}%"
        base_stmt = base_stmt.where(
            or_(Task.title.ilike(pattern), Task.description.ilike(pattern))
        )

    # Count total before pagination
    count_stmt = select(func.count()).select_from(base_stmt.subquery())
    total = (await db.execute(count_stmt)).scalar_one()

    paginated_stmt = base_stmt.order_by(Task.created_at.desc()).offset((page - 1) * size).limit(size)
    tasks = (await db.execute(paginated_stmt)).scalars().all()

    return paginate(list(tasks), total, page, size)


async def get_task(db: AsyncSession, task_id: uuid.UUID, current_user: User) -> Task:
    """Retrieve a single task with role-based access check."""
    stmt = (
        select(Task)
        .where(Task.id == task_id)
        .options(selectinload(Task.assignee), selectinload(Task.creator))
    )
    stmt = _scoped_query(stmt, current_user)
    task = (await db.execute(stmt)).scalar_one_or_none()

    if task is None:
        raise_not_found("Task")
    return task


async def update_task(
    db: AsyncSession,
    task_id: uuid.UUID,
    data: TaskUpdate,
    current_user: User,
) -> Task:
    """Update a task with permission and status-workflow checks."""
    role = current_user.role.name

    # Fetch the task (role-scoped)
    task = await get_task(db, task_id, current_user)

    # Granular permission checks
    if role == RoleName.USER:
        # Users may only update the status of their own assigned task
        allowed_fields = {"status"}
        provided = {k for k, v in data.model_dump(exclude_none=True).items()}
        if provided - allowed_fields:
            raise_forbidden("Users can only update task status.")
        if data.assigned_to is not None and data.assigned_to != task.assigned_to:
            raise_forbidden("Users cannot reassign tasks.")

    if role == RoleName.MANAGER:
        # Managers cannot delete but can update title/desc/status/due_date/assignee
        if data.assigned_to is not None:
            assignee_result = await db.execute(select(User).where(User.id == data.assigned_to))
            if assignee_result.scalar_one_or_none() is None:
                raise_not_found("Assignee user")

    # Status workflow validation
    if data.status is not None and data.status != task.status:
        _assert_status_transition(task.status, data.status)

    # Apply updates
    update_data = data.model_dump(exclude_none=True)
    for field, value in update_data.items():
        setattr(task, field, value)

    task.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await db.refresh(task, attribute_names=["assignee", "creator"])
    return task


async def delete_task(
    db: AsyncSession,
    task_id: uuid.UUID,
    current_user: User,
) -> None:
    """Permanently delete a task. ADMIN only."""
    # Fetch without role scope — ADMIN can delete any task
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if task is None:
        raise_not_found("Task")
    await db.delete(task)
    await db.flush()


async def assign_task(
    db: AsyncSession,
    task_id: uuid.UUID,
    assignee_id: uuid.UUID,
    current_user: User,
) -> Task:
    """Assign a task to a user. ADMIN and MANAGER only."""
    role = current_user.role.name

    # Fetch task with role-scope
    task = await get_task(db, task_id, current_user)

    # Verify target user exists
    assignee_result = await db.execute(
        select(User).where(User.id == assignee_id).options(selectinload(User.role))
    )
    assignee = assignee_result.scalar_one_or_none()
    if assignee is None:
        raise_not_found("Assignee user")

    task.assigned_to = assignee_id
    await db.flush()
    await db.refresh(task, attribute_names=["assignee", "creator"])
    return task
