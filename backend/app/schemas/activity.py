"""Pydantic schemas for daily activities and the assignable-user list."""

from datetime import date, datetime, time

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import CATEGORY_COLORS, ActivityStatus, Priority


class AssignableUser(BaseModel):
    """Minimal user info for assign dropdowns (no email or permissions)."""

    id: int
    username: str
    full_name: str


class UserRef(BaseModel):
    id: int
    username: str
    full_name: str


class ProjectRef(BaseModel):
    id: int
    code: str
    name: str


class CategoryRef(BaseModel):
    id: int
    name: str
    color: str = 'green'


class ActivityCategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    color: str = Field(default='green', max_length=20)

    @field_validator('color')
    @classmethod
    def check_color(cls, value: str) -> str:
        clean = value.strip().lower()
        if clean not in CATEGORY_COLORS:
            raise ValueError(f'Color must be one of: {", ".join(CATEGORY_COLORS)}.')
        return clean


class ActivityCategoryOut(BaseModel):
    id: int
    name: str
    color: str = 'green'
    used: int = 0


class ActivityBase(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=5000)
    activity_date: date
    start_time: time | None = None
    end_time: time | None = None
    status: ActivityStatus = ActivityStatus.started
    priority: Priority = Priority.medium
    assignee_id: int | None = None
    project_id: int | None = None
    category_id: int | None = None

    @field_validator('title')
    @classmethod
    def check_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError('Title is required.')
        return cleaned

    @model_validator(mode='after')
    def check_times(self) -> 'ActivityBase':
        if self.start_time and self.end_time and self.end_time < self.start_time:
            raise ValueError('End time cannot be earlier than start time.')
        return self


class ActivityCreate(ActivityBase):
    pass


class ActivityUpdate(ActivityBase):
    pass


class ActivityStatusUpdate(BaseModel):
    status: ActivityStatus


class ActivityOut(BaseModel):
    id: int
    title: str
    description: str | None
    activity_date: date
    start_time: time | None
    end_time: time | None
    status: ActivityStatus
    priority: Priority
    assignee: UserRef | None
    project: ProjectRef | None
    category: CategoryRef | None = None
    created_by: int | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime
