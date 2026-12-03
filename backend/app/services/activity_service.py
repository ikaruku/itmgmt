"""Daily activity business logic."""

from datetime import date, datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import ACTIVITY_CLOSED_STATUSES, Activity, ActivityStatus, Project, User
from app.schemas.activity import ActivityCreate, ActivityOut, ActivityUpdate, ProjectRef, UserRef
from app.services.audit_service import record_audit


def to_activity_out(activity: Activity) -> ActivityOut:
    assignee = activity.assignee
    project = activity.project
    return ActivityOut(
        id=activity.id,
        title=activity.title,
        description=activity.description,
        activity_date=activity.activity_date,
        start_time=activity.start_time,
        end_time=activity.end_time,
        status=activity.status,
        priority=activity.priority,
        assignee=UserRef(id=assignee.id, username=assignee.username, full_name=assignee.full_name)
        if assignee
        else None,
        project=ProjectRef(id=project.id, code=project.code, name=project.name) if project else None,
        created_by=activity.created_by,
        closed_at=activity.closed_at,
        created_at=activity.created_at,
        updated_at=activity.updated_at,
    )


def _query():
    return select(Activity).options(selectinload(Activity.assignee), selectinload(Activity.project))


def _apply_status(activity: Activity, new_status: ActivityStatus) -> None:
    """Set status and keep `closed_at` in sync (closed = solved)."""
    activity.status = new_status
    activity.closed_at = datetime.now(timezone.utc) if new_status in ACTIVITY_CLOSED_STATUSES else None


def _check_references(session: Session, assignee_id: int | None, project_id: int | None) -> None:
    if assignee_id is not None:
        user = session.scalar(select(User).where(User.id == assignee_id, User.is_active.is_(True)))
        if user is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Assignee must be an active user.')
    if project_id is not None and session.get(Project, project_id) is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Project not found.')


def list_activities(
    session: Session,
    date_from: date | None = None,
    date_to: date | None = None,
    status_filter: ActivityStatus | None = None,
    assignee_id: int | None = None,
    project_id: int | None = None,
    search: str | None = None,
) -> list[Activity]:
    """List activities; `date_from`/`date_to` make it usable for calendar ranges and exports."""
    stmt = _query().order_by(Activity.activity_date.asc(), Activity.start_time.asc().nulls_last(), Activity.id.asc())
    if date_from:
        stmt = stmt.where(Activity.activity_date >= date_from)
    if date_to:
        stmt = stmt.where(Activity.activity_date <= date_to)
    if status_filter:
        stmt = stmt.where(Activity.status == status_filter)
    if assignee_id:
        stmt = stmt.where(Activity.assignee_id == assignee_id)
    if project_id:
        stmt = stmt.where(Activity.project_id == project_id)
    if search and search.strip():
        pattern = f'%{search.strip()}%'
        stmt = stmt.where(or_(Activity.title.ilike(pattern), Activity.description.ilike(pattern)))
    return list(session.scalars(stmt).all())


def get_activity_or_404(session: Session, activity_id: int) -> Activity:
    activity = session.scalar(_query().where(Activity.id == activity_id))
    if activity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Activity not found.')
    return activity


def create_activity(session: Session, actor_id: int, payload: ActivityCreate) -> Activity:
    _check_references(session, payload.assignee_id, payload.project_id)
    data = payload.model_dump(exclude={'status'})
    activity = Activity(created_by=actor_id, **data)
    _apply_status(activity, payload.status)
    session.add(activity)
    session.flush()
    record_audit(
        session,
        actor_user_id=actor_id,
        action='activity.created',
        target=activity.title,
        detail={'id': activity.id, 'status': activity.status.value, 'assignee_id': activity.assignee_id},
    )
    session.commit()
    return get_activity_or_404(session, activity.id)


def update_activity(
    session: Session, actor_id: int, activity_id: int, payload: ActivityUpdate
) -> tuple[Activity, int | None]:
    """Update an activity. Returns (activity, new_assignee_id) where new_assignee_id is set only if it changed."""
    activity = get_activity_or_404(session, activity_id)
    _check_references(session, payload.assignee_id, payload.project_id)

    previous_assignee = activity.assignee_id
    for key, value in payload.model_dump(exclude={'status'}).items():
        setattr(activity, key, value)
    if payload.status != activity.status:
        _apply_status(activity, payload.status)

    record_audit(
        session,
        actor_user_id=actor_id,
        action='activity.updated',
        target=activity.title,
        detail={'id': activity.id, 'status': activity.status.value},
    )
    session.commit()
    changed = payload.assignee_id if payload.assignee_id != previous_assignee else None
    return get_activity_or_404(session, activity_id), changed


def update_activity_status(session: Session, actor_id: int, activity_id: int, new_status: ActivityStatus) -> Activity:
    activity = get_activity_or_404(session, activity_id)
    old_status = activity.status
    _apply_status(activity, new_status)
    record_audit(
        session,
        actor_user_id=actor_id,
        action='activity.status_changed',
        target=activity.title,
        detail={'id': activity.id, 'from': old_status.value, 'to': new_status.value},
    )
    session.commit()
    return get_activity_or_404(session, activity_id)


def delete_activity(session: Session, actor_id: int, activity_id: int) -> str:
    activity = get_activity_or_404(session, activity_id)
    title = activity.title
    session.delete(activity)
    record_audit(session, actor_user_id=actor_id, action='activity.deleted', target=title, detail={'id': activity_id})
    session.commit()
    return title


def list_assignable_users(session: Session) -> list[User]:
    """Active login users that can be chosen as assignee / member."""
    return list(session.scalars(select(User).where(User.is_active.is_(True)).order_by(User.full_name.asc())).all())
