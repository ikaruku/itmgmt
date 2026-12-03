"""Projects, project members, and project tasks (phases/stages)."""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import Priority, WorkStatus


class Project(TimestampMixin, Base):
    __tablename__ = 'projects'
    __table_args__ = (Index('ix_projects_dates', 'start_date', 'due_date'),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True)  # e.g. PRJ-001
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date)
    status: Mapped[WorkStatus] = mapped_column(
        Enum(WorkStatus, name='work_status'), default=WorkStatus.accepted, index=True
    )
    priority: Mapped[Priority] = mapped_column(Enum(Priority, name='priority_level'), default=Priority.medium)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'), index=True)
    color: Mapped[str | None] = mapped_column(String(20))
    created_by: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    owner = relationship('User', foreign_keys=[owner_id])
    members: Mapped[list['ProjectMember']] = relationship(
        back_populates='project', cascade='all, delete-orphan'
    )
    tasks: Mapped[list['ProjectTask']] = relationship(
        back_populates='project',
        cascade='all, delete-orphan',
        order_by='(ProjectTask.sort_order, ProjectTask.start_date, ProjectTask.id)',
    )
    files: Mapped[list['ProjectFile']] = relationship(
        back_populates='project',
        cascade='all, delete-orphan',
        order_by='ProjectFile.id.desc()',
    )


class ProjectMember(Base):
    __tablename__ = 'project_members'
    __table_args__ = (UniqueConstraint('project_id', 'user_id', name='uq_project_member'),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey('projects.id', ondelete='CASCADE'), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)

    project: Mapped['Project'] = relationship(back_populates='members')
    user = relationship('User')


class ProjectTask(TimestampMixin, Base):
    """A stage/task item inside a project (displayed in the project Gantt summary)."""

    __tablename__ = 'project_tasks'
    __table_args__ = (Index('ix_project_tasks_dates', 'start_date', 'due_date'),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey('projects.id', ondelete='CASCADE'), index=True)
    phase: Mapped[str] = mapped_column(String(60), default='Planning')
    phase_color: Mapped[str] = mapped_column(String(20), default='teal')
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date)
    status: Mapped[WorkStatus] = mapped_column(
        Enum(WorkStatus, name='work_status', create_type=False), default=WorkStatus.accepted, index=True
    )
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'), index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    project: Mapped['Project'] = relationship(back_populates='tasks')
    assignee = relationship('User', foreign_keys=[assignee_id])


class ProjectFile(Base):
    """Uploaded attachment belonging to a project (stored on disk under UPLOAD_DIR)."""

    __tablename__ = 'project_files'

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey('projects.id', ondelete='CASCADE'), index=True)
    original_name: Mapped[str] = mapped_column(String(255))
    stored_name: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(120), default='application/octet-stream')
    size_bytes: Mapped[int] = mapped_column(Integer)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    project: Mapped['Project'] = relationship(back_populates='files')
    uploader = relationship('User', foreign_keys=[uploaded_by])
