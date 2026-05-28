"""User response schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr


class RoleOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    name: str


class UserOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    email: EmailStr
    full_name: str
    is_active: bool
    role: RoleOut
    created_at: datetime


class PaginatedUsersOut(BaseModel):
    items: list[UserOut]
    total: int
    page: int
    size: int
    pages: int
