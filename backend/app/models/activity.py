"""Daily activities."""

from datetime import date, datetime, time

from sqlalchemy import Date, DateTime, Enum, ForeignKey, String, Text, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import ActivityStatus, Priority


class ActivityCategory(Base):
    __tablename__ = 'activity_categories'

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    color: Mapped[str] = mapped_column(String(20), nullable=False, default='green', server_default='green')


class Activity(TimestampMixin, Base):
    __tablename__ = 'activities'

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    activity_date: Mapped[date] = mapped_column(Date, index=True)
    start_time: Mapped[time | None] = mapped_column(Time)
    end_time: Mapped[time | None] = mapped_column(Time)
    status: Mapped[ActivityStatus] = mapped_column(
        Enum(ActivityStatus, name='activity_status'), default=ActivityStatus.started, index=True
    )
    priority: Mapped[Priority] = mapped_column(Enum(Priority, name='priority_level'), default=Priority.medium)
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'), index=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey('projects.id', ondelete='SET NULL'), index=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey('activity_categories.id', ondelete='RESTRICT'), index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    assignee = relationship('User', foreign_keys=[assignee_id])
    project = relationship('Project')
    category = relationship('ActivityCategory')
