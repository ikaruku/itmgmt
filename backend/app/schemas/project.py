"""Pydantic schemas for projects and project tasks (phases)."""

from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import Priority, WorkStatus
from app.schemas.activity import UserRef

PHASE_COLORS = ('teal', 'amber', 'blue', 'pink', 'purple', 'green')


class ProjectBase(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=5000)
    start_date: date
    due_date: date
    status: WorkStatus = WorkStatus.accepted
    priority: Priority = Priority.medium
    owner_id: int | None = None
    color: str | None = Field(default=None, max_length=20)

    @field_validator('name')
    @classmethod
    def check_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError('Project name is required.')
        return cleaned

    @model_validator(mode='after')
    def check_dates(self) -> 'ProjectBase':
        if self.due_date < self.start_date:
            raise ValueError('Due date cannot be earlier than start date.')
        return self


class ProjectCreate(ProjectBase):
    pass


class ProjectUpdate(ProjectBase):
    pass


class ProjectStatusUpdate(BaseModel):
    status: WorkStatus


class ProjectOut(BaseModel):
    id: int
    code: str
    name: str
    description: str | None
    start_date: date
    due_date: date
    status: WorkStatus
    priority: Priority
    owner: UserRef | None
    members: list[UserRef]
    color: str | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ProjectTaskBase(BaseModel):
    phase: str = Field(min_length=1, max_length=60, default='Planning')
    phase_color: str = Field(default='teal', max_length=20)
    title: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=5000)
    start_date: date
    due_date: date
    status: WorkStatus = WorkStatus.accepted
    assignee_id: int | None = None
    sort_order: int = 0

    @field_validator('phase', 'title')
    @classmethod
    def check_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError('Field cannot be empty.')
        return cleaned

    @field_validator('phase_color')
    @classmethod
    def check_phase_color(cls, value: str) -> str:
        cleaned = value.strip().lower()
        return cleaned if cleaned in PHASE_COLORS else 'teal'

    @model_validator(mode='after')
    def check_dates(self) -> 'ProjectTaskBase':
        if self.due_date < self.start_date:
            raise ValueError('Due date cannot be earlier than start date.')
        return self


class ProjectTaskCreate(ProjectTaskBase):
    pass


class ProjectTaskUpdate(ProjectTaskBase):
    pass


class ProjectTaskStatusUpdate(BaseModel):
    status: WorkStatus


class ProjectTaskReorder(BaseModel):
    task_ids: list[int] = Field(min_length=1)


class ProjectTaskOut(BaseModel):
    id: int
    project_id: int
    phase: str
    phase_color: str
    title: str
    description: str | None
    start_date: date
    due_date: date
    status: WorkStatus
    assignee: UserRef | None
    sort_order: int
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ProjectFileOut(BaseModel):
    id: int
    project_id: int
    original_name: str
    content_type: str
    size_bytes: int
    uploader: UserRef | None
    created_at: datetime


class ProjectDetailOut(ProjectOut):
    tasks: list[ProjectTaskOut]
    files: list[ProjectFileOut]
