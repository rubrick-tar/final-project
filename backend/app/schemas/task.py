from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]
Priority = Literal["low", "medium", "high"]
Status = Literal["todo", "in_progress", "done"]


class TaskCreate(BaseModel):
    title: Title
    description: Description | None = None
    priority: Priority = "medium"
    status: Status = "todo"
    due_date: datetime | None = None
    source_email_id: UUID | None = None


class TaskUpdate(BaseModel):
    title: Title | None = None
    description: Description | None = None
    priority: Priority | None = None
    status: Status | None = None
    due_date: datetime | None = None

    @model_validator(mode="after")
    def required_fields_are_not_null(self):
        for name in ("title", "priority", "status"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source_email_id: UUID | None
    title: str
    description: str | None
    priority: str
    status: str
    due_date: datetime | None
    created_at: datetime
    updated_at: datetime


class TaskSuggestion(BaseModel):
    title: Title
    description: Description | None = None
    priority: Priority = "medium"
    due_date: datetime | None = None


class TaskSuggestions(BaseModel):
    suggestions: list[TaskSuggestion]
