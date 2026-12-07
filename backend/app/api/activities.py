"""Daily activity routes, Excel export, and the assignable-user list."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, has_permission, require_permission
from app.db.session import get_session
from app.models import ActivityStatus, User
from app.realtime.events import emit_event, emit_user_event
from app.schemas.activity import (
    ActivityCategoryIn,
    ActivityCategoryOut,
    ActivityCreate,
    ActivityOut,
    ActivityStatusUpdate,
    ActivityUpdate,
    AssignableUser,
)
from app.schemas.auth import MessageResponse
from app.services.activity_service import (
    create_activity,
    create_category,
    delete_activity,
    delete_category,
    list_activities,
    list_assignable_users,
    list_categories,
    to_activity_out,
    update_activity,
    update_activity_status,
    update_category,
)
from app.services.audit_service import record_audit
from app.services.export_service import XLSX_MEDIA_TYPE, export_activities_xlsx

router = APIRouter(prefix='/api', tags=['Activities'])

MENU = 'daily_activities'


async def _notify_assignment(assignee_id: int | None, activity: ActivityOut) -> None:
    """Tell the newly assigned user (if any) so the UI can show a toast."""
    if assignee_id is not None:
        await emit_user_event(
            assignee_id, 'activity.assigned', {'activity_id': activity.id, 'title': activity.title}
        )


def _export_filename(prefix: str, date_from: date | None, date_to: date | None) -> str:
    if date_from and date_to:
        return f'{prefix}-{date_from.isoformat()}_to_{date_to.isoformat()}.xlsx'
    return f'{prefix}-report.xlsx'


@router.get('/assignable-users', response_model=list[AssignableUser])
def get_assignable_users(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[AssignableUser]:
    # Any activity-related Read permission is enough; Users access is not required.
    if not (has_permission(user, 'daily_activities') or has_permission(user, 'projects')):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='You do not have permission to list users.')
    return [AssignableUser(id=u.id, username=u.username, full_name=u.full_name) for u in list_assignable_users(session)]


@router.get('/activities', response_model=list[ActivityOut])
def get_activities(
    date_from: date | None = Query(default=None, alias='from'),
    date_to: date | None = Query(default=None, alias='to'),
    status_filter: ActivityStatus | None = Query(default=None, alias='status'),
    assignee_id: int | None = Query(default=None),
    project_id: int | None = Query(default=None),
    category_id: int | None = Query(default=None),
    search: str | None = Query(default=None),
    _actor: User = Depends(require_permission(MENU, 'read')),
    session: Session = Depends(get_session),
) -> list[ActivityOut]:
    items = list_activities(session, date_from, date_to, status_filter, assignee_id, project_id, category_id, search)
    return [to_activity_out(a) for a in items]


@router.get('/activities/export')
def export_activities(
    date_from: date | None = Query(default=None, alias='from'),
    date_to: date | None = Query(default=None, alias='to'),
    status_filter: ActivityStatus | None = Query(default=None, alias='status'),
    assignee_id: int | None = Query(default=None),
    project_id: int | None = Query(default=None),
    category_id: int | None = Query(default=None),
    search: str | None = Query(default=None),
    actor: User = Depends(require_permission(MENU, 'read')),
    session: Session = Depends(get_session),
) -> Response:
    items = list_activities(session, date_from, date_to, status_filter, assignee_id, project_id, category_id, search)
    content = export_activities_xlsx(
        items,
        date_from=date_from,
        date_to=date_to,
        exported_by=f'{actor.full_name} (@{actor.username})',
    )
    filename = _export_filename('daily-activities', date_from, date_to)
    record_audit(
        session,
        actor_user_id=actor.id,
        action='activity.exported',
        target=filename,
        detail={'count': len(items)},
    )
    session.commit()
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )


@router.post('/activities', response_model=ActivityOut, status_code=status.HTTP_201_CREATED)
async def post_activity(
    payload: ActivityCreate,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> ActivityOut:
    out = to_activity_out(create_activity(session, actor.id, payload))
    await emit_event('activity.created', {'activity_id': out.id})
    await _notify_assignment(payload.assignee_id, out)
    return out


@router.put('/activities/{activity_id}', response_model=ActivityOut)
async def put_activity(
    activity_id: int,
    payload: ActivityUpdate,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> ActivityOut:
    activity, new_assignee = update_activity(session, actor.id, activity_id, payload)
    out = to_activity_out(activity)
    await emit_event('activity.updated', {'activity_id': out.id})
    await _notify_assignment(new_assignee, out)
    return out


@router.patch('/activities/{activity_id}/status', response_model=ActivityOut)
async def patch_activity_status(
    activity_id: int,
    payload: ActivityStatusUpdate,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> ActivityOut:
    out = to_activity_out(update_activity_status(session, actor.id, activity_id, payload.status))
    await emit_event('activity.updated', {'activity_id': out.id})
    return out


@router.delete('/activities/{activity_id}', response_model=MessageResponse)
async def remove_activity(
    activity_id: int,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> MessageResponse:
    title = delete_activity(session, actor.id, activity_id)
    await emit_event('activity.deleted', {'activity_id': activity_id})
    return MessageResponse(message=f'Activity "{title}" deleted.')


@router.get('/activity-categories', response_model=list[ActivityCategoryOut])
def get_activity_categories(
    _actor: User = Depends(require_permission(MENU, 'read')),
    session: Session = Depends(get_session),
) -> list[ActivityCategoryOut]:
    return list_categories(session)


@router.post('/activity-categories', response_model=ActivityCategoryOut, status_code=status.HTTP_201_CREATED)
async def post_activity_category(
    payload: ActivityCategoryIn,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> ActivityCategoryOut:
    out = create_category(session, actor.id, payload)
    await emit_event('activity.categories.changed', {'category_id': out.id})
    return out


@router.put('/activity-categories/{category_id}', response_model=ActivityCategoryOut)
async def put_activity_category(
    category_id: int,
    payload: ActivityCategoryIn,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> ActivityCategoryOut:
    out = update_category(session, actor.id, category_id, payload)
    await emit_event('activity.categories.changed', {'category_id': out.id})
    return out


@router.delete('/activity-categories/{category_id}', response_model=MessageResponse)
async def remove_activity_category(
    category_id: int,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> MessageResponse:
    name = delete_category(session, actor.id, category_id)
    await emit_event('activity.categories.changed', {'category_id': category_id})
    return MessageResponse(message=f'Category "{name}" deleted.')
