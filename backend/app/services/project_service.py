"""Project and project task (phase) business logic."""

from datetime import date, datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import CLOSED_STATUSES, Project, ProjectFile, ProjectTask, User, WorkStatus
from app.schemas.activity import UserRef
from app.schemas.project import (
    ProjectCreate,
    ProjectDetailOut,
    ProjectOut,
    ProjectTaskCreate,
    ProjectTaskOut,
    ProjectTaskUpdate,
    ProjectUpdate,
)
from app.services.audit_service import record_audit
from app.services.project_file_service import delete_project_upload_dir, to_project_file_out


def _user_ref(user: User) -> UserRef:
    return UserRef(id=user.id, username=user.username, full_name=user.full_name)


def to_project_task_out(task: ProjectTask) -> ProjectTaskOut:
    return ProjectTaskOut(
        id=task.id,
        project_id=task.project_id,
        phase=task.phase,
        phase_color=task.phase_color,
        title=task.title,
        description=task.description,
        start_date=task.start_date,
        due_date=task.due_date,
        status=task.status,
        assignee=_user_ref(task.assignee) if task.assignee else None,
        sort_order=task.sort_order,
        closed_at=task.closed_at,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def _stage_assignees(project: Project) -> list[User]:
    """Distinct active/assigned users across the project's stage tasks."""
    by_id = {t.assignee.id: t.assignee for t in project.tasks if t.assignee is not None}
    return sorted(by_id.values(), key=lambda u: u.full_name.lower())


def to_project_out(project: Project) -> ProjectOut:
    return ProjectOut(
        id=project.id,
        code=project.code,
        name=project.name,
        description=project.description,
        start_date=project.start_date,
        due_date=project.due_date,
        status=project.status,
        priority=project.priority,
        owner=_user_ref(project.owner) if project.owner else None,
        members=[_user_ref(u) for u in _stage_assignees(project)],
        color=project.color,
        closed_at=project.closed_at,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


def to_project_detail_out(project: Project) -> ProjectDetailOut:
    base = to_project_out(project)
    return ProjectDetailOut(
        **base.model_dump(),
        tasks=[to_project_task_out(t) for t in project.tasks],
        files=[to_project_file_out(f) for f in project.files],
    )


def _query():
    return select(Project).options(
        selectinload(Project.owner),
        selectinload(Project.tasks).selectinload(ProjectTask.assignee),
    )


def _detail_query():
    return _query().options(selectinload(Project.files).selectinload(ProjectFile.uploader))


def _apply_status(item: Project | ProjectTask, new_status: WorkStatus) -> None:
    """Set status and keep `closed_at` in sync (closed = completed or cancelled)."""
    item.status = new_status
    item.closed_at = datetime.now(timezone.utc) if new_status in CLOSED_STATUSES else None


def _next_code(session: Session) -> str:
    """Generate the next readable code: PRJ-001, PRJ-002, ... (based on the highest id)."""
    last_id = session.scalar(select(func.max(Project.id))) or 0
    number = last_id + 1
    while session.scalar(select(Project.id).where(Project.code == f'PRJ-{number:03d}')) is not None:
        number += 1
    return f'PRJ-{number:03d}'


def _check_users(session: Session, owner_id: int | None, member_ids: list[int]) -> None:
    wanted = set(member_ids)
    if owner_id is not None:
        wanted.add(owner_id)
    if not wanted:
        return
    active_ids = set(session.scalars(select(User.id).where(User.id.in_(wanted), User.is_active.is_(True))).all())
    if wanted - active_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail='Owner and members must be active users.'
        )


def _check_assignee(session: Session, assignee_id: int | None) -> None:
    if assignee_id is None:
        return
    exists = session.scalar(select(User.id).where(User.id == assignee_id, User.is_active.is_(True)))
    if exists is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Assignee must be an active user.')


def list_projects(
    session: Session,
    date_from: date | None = None,
    date_to: date | None = None,
    status_filter: WorkStatus | None = None,
    owner_id: int | None = None,
    participant_id: int | None = None,
    search: str | None = None,
) -> list[Project]:
    """List projects. With `from`/`to`, returns projects whose timeline overlaps that range."""
    stmt = _query().order_by(Project.start_date.asc(), Project.id.asc())
    if date_from:
        stmt = stmt.where(Project.due_date >= date_from)
    if date_to:
        stmt = stmt.where(Project.start_date <= date_to)
    if status_filter:
        stmt = stmt.where(Project.status == status_filter)
    if owner_id:
        stmt = stmt.where(Project.owner_id == owner_id)
    if participant_id:
        stmt = stmt.where(
            or_(
                Project.owner_id == participant_id,
                Project.tasks.any(ProjectTask.assignee_id == participant_id),
            )
        )
    if search and search.strip():
        pattern = f'%{search.strip()}%'
        stmt = stmt.where(
            or_(Project.name.ilike(pattern), Project.code.ilike(pattern), Project.description.ilike(pattern))
        )
    return list(session.scalars(stmt).all())


def get_project_or_404(session: Session, project_id: int, with_tasks: bool = False) -> Project:
    stmt = _detail_query() if with_tasks else _query()
    project = session.scalar(stmt.where(Project.id == project_id))
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Project not found.')
    return project


def create_project(session: Session, actor_id: int, payload: ProjectCreate) -> Project:
    _check_users(session, payload.owner_id, [])
    project = Project(
        code=_next_code(session),
        name=payload.name,
        description=payload.description,
        start_date=payload.start_date,
        due_date=payload.due_date,
        priority=payload.priority,
        owner_id=payload.owner_id,
        color=payload.color,
        created_by=actor_id,
    )
    _apply_status(project, payload.status)
    session.add(project)
    session.flush()
    record_audit(
        session,
        actor_user_id=actor_id,
        action='project.created',
        target=f'{project.code} {project.name}',
        detail={'id': project.id, 'owner_id': project.owner_id},
    )
    session.commit()
    return get_project_or_404(session, project.id)


def _expand_project_timeline(project: Project) -> None:
    """Ensure the project's start/due dates expand to cover all of its stage tasks."""
    for t in project.tasks:
        if t.start_date < project.start_date:
            project.start_date = t.start_date
        if t.due_date > project.due_date:
            project.due_date = t.due_date


def update_project(
    session: Session, actor_id: int, project_id: int, payload: ProjectUpdate
) -> tuple[Project, set[int]]:
    """Update a project. Returns (project, newly_assigned_owner_ids) so callers can notify them."""
    project = get_project_or_404(session, project_id)
    _check_users(session, payload.owner_id, [])

    previous_owner = project.owner_id

    project.name = payload.name
    project.description = payload.description
    project.start_date = payload.start_date
    project.due_date = payload.due_date
    _expand_project_timeline(project)
    project.priority = payload.priority
    project.owner_id = payload.owner_id
    project.color = payload.color
    if payload.status != project.status:
        _apply_status(project, payload.status)

    record_audit(
        session,
        actor_user_id=actor_id,
        action='project.updated',
        target=f'{project.code} {project.name}',
        detail={'id': project.id, 'status': project.status.value},
    )
    session.commit()
    newly_involved = {payload.owner_id} if payload.owner_id and payload.owner_id != previous_owner else set()
    return get_project_or_404(session, project_id), newly_involved


def update_project_status(session: Session, actor_id: int, project_id: int, new_status: WorkStatus) -> Project:
    project = get_project_or_404(session, project_id)
    old_status = project.status
    _apply_status(project, new_status)
    record_audit(
        session,
        actor_user_id=actor_id,
        action='project.status_changed',
        target=f'{project.code} {project.name}',
        detail={'id': project.id, 'from': old_status.value, 'to': new_status.value},
    )
    session.commit()
    return get_project_or_404(session, project_id)


def delete_project(session: Session, actor_id: int, project_id: int) -> str:
    """Delete a project. Linked activities stay (their project link becomes empty)."""
    project = get_project_or_404(session, project_id)
    label = f'{project.code} {project.name}'
    session.delete(project)
    record_audit(session, actor_user_id=actor_id, action='project.deleted', target=label, detail={'id': project_id})
    session.commit()
    delete_project_upload_dir(project_id)
    return label


# ---------- Project Tasks (Phases / Stages) ----------


def _get_task_or_404(session: Session, project_id: int, task_id: int) -> ProjectTask:
    task = session.scalar(
        select(ProjectTask)
        .options(selectinload(ProjectTask.assignee))
        .where(ProjectTask.id == task_id, ProjectTask.project_id == project_id)
    )
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Project task not found.')
    return task


def create_project_task(session: Session, actor_id: int, project_id: int, payload: ProjectTaskCreate) -> ProjectTask:
    project = get_project_or_404(session, project_id)
    _check_assignee(session, payload.assignee_id)
    data = payload.model_dump(exclude={'status'})
    if data.get('sort_order', 0) == 0:
        max_order = session.scalar(select(func.max(ProjectTask.sort_order)).where(ProjectTask.project_id == project.id))
        data['sort_order'] = (max_order or 0) + 1
    task = ProjectTask(project_id=project.id, created_by=actor_id, **data)
    _apply_status(task, payload.status)
    session.add(task)
    session.flush()
    if task.start_date < project.start_date:
        project.start_date = task.start_date
    if task.due_date > project.due_date:
        project.due_date = task.due_date
    record_audit(
        session,
        actor_user_id=actor_id,
        action='project_task.created',
        target=f'{project.code} / {task.phase} / {task.title}',
        detail={'project_id': project.id, 'task_id': task.id},
    )
    session.commit()
    return _get_task_or_404(session, project.id, task.id)


def update_project_task(
    session: Session, actor_id: int, project_id: int, task_id: int, payload: ProjectTaskUpdate
) -> tuple[ProjectTask, int | None]:
    project = get_project_or_404(session, project_id)
    task = _get_task_or_404(session, project.id, task_id)
    _check_assignee(session, payload.assignee_id)
    previous_assignee = task.assignee_id

    for key, value in payload.model_dump(exclude={'status'}).items():
        setattr(task, key, value)
    if payload.status != task.status:
        _apply_status(task, payload.status)
    if task.start_date < project.start_date:
        project.start_date = task.start_date
    if task.due_date > project.due_date:
        project.due_date = task.due_date

    record_audit(
        session,
        actor_user_id=actor_id,
        action='project_task.updated',
        target=f'{project.code} / {task.phase} / {task.title}',
        detail={'project_id': project.id, 'task_id': task.id, 'status': task.status.value},
    )
    session.commit()
    changed = payload.assignee_id if payload.assignee_id != previous_assignee else None
    return _get_task_or_404(session, project.id, task.id), changed


def update_project_task_status(
    session: Session, actor_id: int, project_id: int, task_id: int, new_status: WorkStatus
) -> ProjectTask:
    project = get_project_or_404(session, project_id)
    task = _get_task_or_404(session, project.id, task_id)
    old_status = task.status
    _apply_status(task, new_status)
    record_audit(
        session,
        actor_user_id=actor_id,
        action='project_task.status_changed',
        target=f'{project.code} / {task.title}',
        detail={'project_id': project.id, 'task_id': task.id, 'from': old_status.value, 'to': new_status.value},
    )
    session.commit()
    return _get_task_or_404(session, project.id, task.id)


def delete_project_task(session: Session, actor_id: int, project_id: int, task_id: int) -> str:
    project = get_project_or_404(session, project_id)
    task = _get_task_or_404(session, project.id, task_id)
    title = task.title
    session.delete(task)
    record_audit(
        session,
        actor_user_id=actor_id,
        action='project_task.deleted',
        target=f'{project.code} / {title}',
        detail={'project_id': project.id, 'task_id': task_id},
    )
    session.commit()
    return title


def reorder_project_tasks(session: Session, actor_id: int, project_id: int, task_ids: list[int]) -> list[ProjectTask]:
    project = get_project_or_404(session, project_id, with_tasks=True)
    by_id = {t.id: t for t in project.tasks}
    if len(task_ids) != len(by_id) or set(task_ids) != set(by_id.keys()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='task_ids must contain every task in this project exactly once.',
        )
    for idx, tid in enumerate(task_ids, start=1):
        by_id[tid].sort_order = idx
    record_audit(
        session,
        actor_user_id=actor_id,
        action='project_task.reordered',
        target=f'{project.code} {project.name}',
        detail={'project_id': project.id, 'task_ids': task_ids},
    )
    session.commit()
    return list(get_project_or_404(session, project.id, with_tasks=True).tasks)
