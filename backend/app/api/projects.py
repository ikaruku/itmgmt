"""Project and project task (phase) routes."""

from datetime import date

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.deps import require_permission
from app.db.session import get_session
from app.models import User, WorkStatus
from app.realtime.events import emit_event, emit_user_event
from app.schemas.auth import MessageResponse
from app.schemas.project import (
    ProjectCreate,
    ProjectDetailOut,
    ProjectFileOut,
    ProjectOut,
    ProjectStatusUpdate,
    ProjectTaskCreate,
    ProjectTaskOut,
    ProjectTaskReorder,
    ProjectTaskStatusUpdate,
    ProjectTaskUpdate,
    ProjectUpdate,
)
from app.services.audit_service import record_audit
from app.services.export_service import XLSX_MEDIA_TYPE, export_project_detail_xlsx, export_projects_xlsx
from app.services.project_file_service import (
    delete_project_file,
    get_project_file_or_404,
    resolve_project_file_path,
    to_project_file_out,
    upload_project_files,
)
from app.services.project_service import (
    create_project,
    create_project_task,
    delete_project,
    delete_project_task,
    get_project_or_404,
    list_projects,
    reorder_project_tasks,
    to_project_detail_out,
    to_project_out,
    to_project_task_out,
    update_project,
    update_project_status,
    update_project_task,
    update_project_task_status,
)

router = APIRouter(prefix='/api/projects', tags=['Projects'])

MENU = 'projects'


async def _notify_involved(user_ids: set[int], actor_id: int, project_id: int, title: str) -> None:
    """Tell newly added owner/members/assignee (except the actor) so the UI can show a toast."""
    for user_id in user_ids - {actor_id}:
        await emit_user_event(user_id, 'project.assigned', {'project_id': project_id, 'title': title})


@router.get('', response_model=list[ProjectOut])
def get_projects(
    date_from: date | None = Query(default=None, alias='from'),
    date_to: date | None = Query(default=None, alias='to'),
    status_filter: WorkStatus | None = Query(default=None, alias='status'),
    owner_id: int | None = Query(default=None),
    participant_id: int | None = Query(default=None),
    search: str | None = Query(default=None),
    _actor: User = Depends(require_permission(MENU, 'read')),
    session: Session = Depends(get_session),
) -> list[ProjectOut]:
    return [
        to_project_out(p)
        for p in list_projects(session, date_from, date_to, status_filter, owner_id, participant_id, search)
    ]


@router.get('/export')
def export_projects(
    date_from: date | None = Query(default=None, alias='from'),
    date_to: date | None = Query(default=None, alias='to'),
    status_filter: WorkStatus | None = Query(default=None, alias='status'),
    owner_id: int | None = Query(default=None),
    participant_id: int | None = Query(default=None),
    search: str | None = Query(default=None),
    actor: User = Depends(require_permission(MENU, 'read')),
    session: Session = Depends(get_session),
) -> Response:
    items = list_projects(session, date_from, date_to, status_filter, owner_id, participant_id, search)
    content = export_projects_xlsx(
        items,
        date_from=date_from,
        date_to=date_to,
        exported_by=f'{actor.full_name} (@{actor.username})',
    )
    filename = (
        f'projects-{date_from.isoformat()}_to_{date_to.isoformat()}.xlsx'
        if date_from and date_to
        else 'projects-report.xlsx'
    )
    record_audit(
        session,
        actor_user_id=actor.id,
        action='project.exported',
        target=filename,
        detail={'count': len(items)},
    )
    session.commit()
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )


@router.get('/{project_id}', response_model=ProjectDetailOut)
def get_project_detail(
    project_id: int,
    _actor: User = Depends(require_permission(MENU, 'read')),
    session: Session = Depends(get_session),
) -> ProjectDetailOut:
    return to_project_detail_out(get_project_or_404(session, project_id, with_tasks=True))


@router.get('/{project_id}/export')
def export_single_project(
    project_id: int,
    actor: User = Depends(require_permission(MENU, 'read')),
    session: Session = Depends(get_session),
) -> Response:
    project = get_project_or_404(session, project_id, with_tasks=True)
    content = export_project_detail_xlsx(project, exported_by=f'{actor.full_name} (@{actor.username})')
    filename = f'{project.code.lower()}-tasks-report.xlsx'
    record_audit(
        session,
        actor_user_id=actor.id,
        action='project.exported',
        target=filename,
        detail={'project_id': project.id, 'task_count': len(project.tasks)},
    )
    session.commit()
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )


@router.post('', response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def post_project(
    payload: ProjectCreate,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> ProjectOut:
    out = to_project_out(create_project(session, actor.id, payload))
    await emit_event('project.created', {'project_id': out.id})
    if payload.owner_id:
        await _notify_involved({payload.owner_id}, actor.id, out.id, out.name)
    return out


@router.put('/{project_id}', response_model=ProjectOut)
async def put_project(
    project_id: int,
    payload: ProjectUpdate,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> ProjectOut:
    project, newly_involved = update_project(session, actor.id, project_id, payload)
    out = to_project_out(project)
    await emit_event('project.updated', {'project_id': out.id})
    await _notify_involved(newly_involved, actor.id, out.id, out.name)
    return out


@router.patch('/{project_id}/status', response_model=ProjectOut)
async def patch_project_status(
    project_id: int,
    payload: ProjectStatusUpdate,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> ProjectOut:
    out = to_project_out(update_project_status(session, actor.id, project_id, payload.status))
    await emit_event('project.updated', {'project_id': out.id})
    return out


@router.delete('/{project_id}', response_model=MessageResponse)
async def remove_project(
    project_id: int,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> MessageResponse:
    label = delete_project(session, actor.id, project_id)
    await emit_event('project.deleted', {'project_id': project_id})
    await emit_event('activity.updated', {'activity_id': None})
    return MessageResponse(message=f'Project "{label}" deleted.')


# ---------- Project Tasks (Phases / Stages) ----------


@router.post('/{project_id}/tasks', response_model=ProjectTaskOut, status_code=status.HTTP_201_CREATED)
async def post_project_task(
    project_id: int,
    payload: ProjectTaskCreate,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> ProjectTaskOut:
    out = to_project_task_out(create_project_task(session, actor.id, project_id, payload))
    await emit_event('project.updated', {'project_id': project_id})
    if payload.assignee_id:
        await _notify_involved({payload.assignee_id}, actor.id, project_id, out.title)
    return out


@router.put('/{project_id}/tasks/reorder', response_model=list[ProjectTaskOut])
async def put_project_tasks_reorder(
    project_id: int,
    payload: ProjectTaskReorder,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> list[ProjectTaskOut]:
    tasks = reorder_project_tasks(session, actor.id, project_id, payload.task_ids)
    await emit_event('project.updated', {'project_id': project_id})
    return [to_project_task_out(t) for t in tasks]


@router.put('/{project_id}/tasks/{task_id}', response_model=ProjectTaskOut)
async def put_project_task(
    project_id: int,
    task_id: int,
    payload: ProjectTaskUpdate,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> ProjectTaskOut:
    task, new_assignee = update_project_task(session, actor.id, project_id, task_id, payload)
    out = to_project_task_out(task)
    await emit_event('project.updated', {'project_id': project_id})
    if new_assignee:
        await _notify_involved({new_assignee}, actor.id, project_id, out.title)
    return out


@router.patch('/{project_id}/tasks/{task_id}/status', response_model=ProjectTaskOut)
async def patch_project_task_status(
    project_id: int,
    task_id: int,
    payload: ProjectTaskStatusUpdate,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> ProjectTaskOut:
    out = to_project_task_out(update_project_task_status(session, actor.id, project_id, task_id, payload.status))
    await emit_event('project.updated', {'project_id': project_id})
    return out


@router.delete('/{project_id}/tasks/{task_id}', response_model=MessageResponse)
async def remove_project_task(
    project_id: int,
    task_id: int,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> MessageResponse:
    title = delete_project_task(session, actor.id, project_id, task_id)
    await emit_event('project.updated', {'project_id': project_id})
    return MessageResponse(message=f'Task "{title}" deleted.')


# ---------- Project File Attachments ----------


@router.post('/{project_id}/files', response_model=list[ProjectFileOut], status_code=status.HTTP_201_CREATED)
async def post_project_files(
    project_id: int,
    files: list[UploadFile] = File(...),
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> list[ProjectFileOut]:
    project = get_project_or_404(session, project_id)
    saved = await upload_project_files(session, actor.id, project, files)
    await emit_event('project.updated', {'project_id': project_id})
    return [to_project_file_out(f) for f in saved]


@router.get('/{project_id}/files/{file_id}/download')
def download_project_file(
    project_id: int,
    file_id: int,
    _actor: User = Depends(require_permission(MENU, 'read')),
    session: Session = Depends(get_session),
) -> FileResponse:
    item = get_project_file_or_404(session, project_id, file_id)
    disk_path = resolve_project_file_path(item)
    return FileResponse(path=disk_path, media_type=item.content_type, filename=item.original_name)


@router.delete('/{project_id}/files/{file_id}', response_model=MessageResponse)
async def remove_project_file(
    project_id: int,
    file_id: int,
    actor: User = Depends(require_permission(MENU, 'write')),
    session: Session = Depends(get_session),
) -> MessageResponse:
    project = get_project_or_404(session, project_id)
    name = delete_project_file(session, actor.id, project, file_id)
    await emit_event('project.updated', {'project_id': project_id})
    return MessageResponse(message=f'File "{name}" deleted.')
