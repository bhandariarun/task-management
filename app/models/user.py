"""User ORM model."""

import uuid

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDMixin


class User(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # Relationships
    role: Mapped["Role"] = relationship("Role", back_populates="users")  # noqa: F821
    assigned_tasks: Mapped[list["Task"]] = relationship(  # noqa: F821
        "Task",
        foreign_keys="Task.assigned_to",
        back_populates="assignee",
    )
    created_tasks: Mapped[list["Task"]] = relationship(  # noqa: F821
        "Task",
        foreign_keys="Task.created_by",
        back_populates="creator",
    )

    def __repr__(self) -> str:
        return f"<User email={self.email}>"
