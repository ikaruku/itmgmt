"""Attachments of baseline transactions (any file type; stored on disk under UPLOAD_DIR/inventory/transactions)."""

from pathlib import Path
import re
import shutil
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models import InvTransaction, InvTransactionFile
from app.models.inventory import TX_TYPES_WITH_FILES
from app.services.audit_service import record_audit

CHUNK_SIZE = 1024 * 1024  # 1 MB
SAFE_CONTENT_TYPE = 'application/octet-stream'  # never let the browser render uploaded files


def _tx_dir(tx_id: int) -> Path:
    return (settings.upload_path / 'inventory' / 'transactions' / str(tx_id)).resolve()


def assert_supports_files(tx: InvTransaction) -> None:
    if tx.tx_type not in TX_TYPES_WITH_FILES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Attachments are only available for Purchase, Transfer and Return transactions.',
        )


def resolve_file_path(item: InvTransactionFile) -> Path:
    base = _tx_dir(item.transaction_id)
    target = (base / item.stored_name).resolve()
    if target.parent != base or not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='File content not found on server.')
    return target


def delete_tx_upload_dir(tx_id: int) -> None:
    """Remove every uploaded file of a deleted transaction."""
    shutil.rmtree(_tx_dir(tx_id), ignore_errors=True)


def _clean_filename(raw_name: str | None) -> tuple[str, str]:
    base = Path((raw_name or '').replace('\\', '/')).name.strip()
    clean = ''.join(ch for ch in base if ord(ch) >= 32)[:255]
    if not clean:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Filename is required.')
    # Keep only a harmless extension on disk; the original name stays in the database.
    ext = re.sub(r'[^a-z0-9]', '', Path(clean).suffix.lower())[:10]
    return clean, f'.{ext}' if ext else ''


async def upload_files(
    session: Session, actor_id: int, tx: InvTransaction, uploads: list[UploadFile]
) -> list[InvTransactionFile]:
    assert_supports_files(tx)
    if not uploads:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Select at least one file to upload.')

    max_bytes = settings.max_upload_mb * 1024 * 1024
    target_dir = _tx_dir(tx.id)
    target_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    created_ids: list[int] = []
    try:
        for upload in uploads:
            original_name, ext = _clean_filename(upload.filename)
            dest = target_dir / f'{uuid4().hex}{ext}'
            written.append(dest)
            size = 0
            with dest.open('wb') as out:
                while True:
                    chunk = await upload.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > max_bytes:
                        raise HTTPException(
                            status_code=413,
                            detail=f'"{original_name}" exceeds the {settings.max_upload_mb} MB limit.',
                        )
                    out.write(chunk)
            record = InvTransactionFile(
                transaction_id=tx.id,
                original_name=original_name,
                stored_name=dest.name,
                content_type=(upload.content_type or SAFE_CONTENT_TYPE)[:120],
                size_bytes=size,
                uploaded_by=actor_id,
            )
            session.add(record)
            session.flush()
            created_ids.append(record.id)
            record_audit(
                session,
                actor_id,
                'inventory.transaction_file.uploaded',
                f'#{tx.id} / {original_name}',
                {'transaction_id': tx.id, 'file_id': record.id, 'size_bytes': size},
            )
        session.commit()
    except Exception:
        session.rollback()
        for path in written:
            path.unlink(missing_ok=True)
        raise

    stmt = (
        select(InvTransactionFile)
        .options(selectinload(InvTransactionFile.uploader))
        .where(InvTransactionFile.id.in_(created_ids))
        .order_by(InvTransactionFile.id.desc())
    )
    return list(session.scalars(stmt).all())


def get_file_or_404(session: Session, tx_id: int, file_id: int) -> InvTransactionFile:
    item = session.scalar(
        select(InvTransactionFile)
        .options(selectinload(InvTransactionFile.uploader))
        .where(InvTransactionFile.id == file_id, InvTransactionFile.transaction_id == tx_id)
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='File not found.')
    return item


def delete_file(session: Session, actor_id: int, tx: InvTransaction, file_id: int) -> str:
    item = get_file_or_404(session, tx.id, file_id)
    name = item.original_name
    disk_path = _tx_dir(tx.id) / item.stored_name
    session.delete(item)
    record_audit(
        session,
        actor_id,
        'inventory.transaction_file.deleted',
        f'#{tx.id} / {name}',
        {'transaction_id': tx.id, 'file_id': file_id},
    )
    session.commit()
    disk_path.unlink(missing_ok=True)
    return name
