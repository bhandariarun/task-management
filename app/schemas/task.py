"""Task request/response schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.task import TaskStatus


class AssigneeOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    full_name: str
    email: str


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    description: str | None = None
    due_date: datetime | None = None
    assigned_to: uuid.UUID | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=500)
    description: str | None = None
    status: TaskStatus | None = None
    due_date: datetime | None = None
    assigned_to: uuid.UUID | None = None


class AssignRequest(BaseModel):
    user_id: uuid.UUID


class TaskOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    title: str
    description: str | None
    status: TaskStatus
    due_date: datetime | None
    assigned_to: uuid.UUID | None
    created_by: uuid.UUID
    assignee: AssigneeOut | None
    creator: AssigneeOut
    created_at: datetime
    updated_at: datetime


class PaginatedTasksOut(BaseModel):
    items: list[TaskOut]
    total: int
    page: int
    size: int
    pages: int
