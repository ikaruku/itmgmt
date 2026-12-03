"""Project file attachment storage, validation, and retrieval."""

from pathlib import Path
import shutil
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models import Project, ProjectFile
from app.schemas.activity import UserRef
from app.schemas.project import ProjectFileOut
from app.services.audit_service import record_audit

ALLOWED_EXTENSIONS = frozenset({
    '.pdf',
    '.doc',
    '.docx',
    '.xls',
    '.xlsx',
    '.csv',
    '.ppt',
    '.pptx',
    '.txt',
    '.png',
    '.jpg',
    '.jpeg',
    '.webp',
    '.zip',
})

CHUNK_SIZE = 1024 * 1024  # 1 MB


def to_project_file_out(item: ProjectFile) -> ProjectFileOut:
    u = item.uploader
    return ProjectFileOut(
        id=item.id,
        project_id=item.project_id,
        original_name=item.original_name,
        content_type=item.content_type,
        size_bytes=item.size_bytes,
        uploader=UserRef(id=u.id, username=u.username, full_name=u.full_name) if u else None,
        created_at=item.created_at,
    )


def _project_dir(project_id: int) -> Path:
    return (settings.upload_path / 'projects' / str(project_id)).resolve()


def resolve_project_file_path(item: ProjectFile) -> Path:
    """Return the validated on-disk path for a stored ProjectFile."""
    base = _project_dir(item.project_id)
    target = (base / item.stored_name).resolve()
    if target.parent != base or not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='File content not found on server.')
    return target


def delete_project_upload_dir(project_id: int) -> None:
    """Remove all uploaded files belonging to a deleted project."""
    shutil.rmtree(_project_dir(project_id), ignore_errors=True)


def _clean_filename(raw_name: str | None) -> tuple[str, str]:
    base = Path((raw_name or '').replace('\\', '/')).name.strip()
    clean = ''.join(ch for ch in base if ord(ch) >= 32)[:255]
    if not clean:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Filename is required.')
    ext = Path(clean).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f'File type "{ext or "unknown"}" is not allowed.',
        )
    return clean, ext


async def upload_project_files(
    session: Session, actor_id: int, project: Project, uploads: list[UploadFile]
) -> list[ProjectFile]:
    """Validate and save one or more uploaded files for `project`."""
    if not uploads:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Select at least one file to upload.')

    max_bytes = settings.max_upload_mb * 1024 * 1024
    target_dir = _project_dir(project.id)
    target_dir.mkdir(parents=True, exist_ok=True)
    written_paths: list[Path] = []
    created_ids: list[int] = []

    try:
        for upload in uploads:
            original_name, ext = _clean_filename(upload.filename)
            stored_name = f'{uuid4().hex}{ext}'
            dest = target_dir / stored_name
            size = 0
            written_paths.append(dest)

            with dest.open('wb') as out:
                while True:
                    chunk = await upload.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > max_bytes:
                        raise HTTPException(
                            status_code=status.HTTP_413_CONTENT_ENTITY_TOO_LARGE
                            if hasattr(status, 'HTTP_413_CONTENT_ENTITY_TOO_LARGE')
                            else 413,
                            detail=f'"{original_name}" exceeds the {settings.max_upload_mb} MB limit.',
                        )
                    out.write(chunk)

            record = ProjectFile(
                project_id=project.id,
                original_name=original_name,
                stored_name=stored_name,
                content_type=(upload.content_type or 'application/octet-stream')[:120],
                size_bytes=size,
                uploaded_by=actor_id,
            )
            session.add(record)
            session.flush()
            created_ids.append(record.id)
            record_audit(
                session,
                actor_user_id=actor_id,
                action='project_file.uploaded',
                target=f'{project.code} / {original_name}',
                detail={'project_id': project.id, 'file_id': record.id, 'size_bytes': size},
            )
        session.commit()
    except Exception:
        session.rollback()
        for p in written_paths:
            p.unlink(missing_ok=True)
        raise

    stmt = (
        select(ProjectFile)
        .options(selectinload(ProjectFile.uploader))
        .where(ProjectFile.id.in_(created_ids))
        .order_by(ProjectFile.id.desc())
    )
    return list(session.scalars(stmt).all())


def get_project_file_or_404(session: Session, project_id: int, file_id: int) -> ProjectFile:
    item = session.scalar(
        select(ProjectFile)
        .options(selectinload(ProjectFile.uploader))
        .where(ProjectFile.id == file_id, ProjectFile.project_id == project_id)
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='File not found.')
    return item


def delete_project_file(session: Session, actor_id: int, project: Project, file_id: int) -> str:
    item = get_project_file_or_404(session, project.id, file_id)
    name = item.original_name
    disk_path = _project_dir(project.id) / item.stored_name

    session.delete(item)
    record_audit(
        session,
        actor_user_id=actor_id,
        action='project_file.deleted',
        target=f'{project.code} / {name}',
        detail={'project_id': project.id, 'file_id': file_id},
    )
    session.commit()
    disk_path.unlink(missing_ok=True)
    return name
