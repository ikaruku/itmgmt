"""Asset Inventory routes: lookups, master data, category fields, baseline, assets and IP usage.

Routes only validate access and call services. Business rules live in `services/inventory/`.
"""

from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, has_permission, require_permission
from app.db.session import get_session
from app.models import User
from app.realtime.events import emit_event
from app.schemas.auth import MessageResponse
from app.schemas.inventory import (
    AssetUpdateIn,
    CategoryFieldCreate,
    CategoryFieldUpdate,
    IpBulkReserveIn,
    IpEntryIn,
    MasterIn,
    TransactionIn,
    VlanPrefixIn,
)
from app.services.audit_service import record_audit
from app.services.export_service import XLSX_MEDIA_TYPE
from app.services.inventory import (
    asset_export,
    asset_service,
    baseline_file_service,
    baseline_service,
    category_field_service,
    ip_export,
    ip_service,
    master_service,
)
from app.services.inventory.baseline_export import export_baseline_xlsx
from app.services.inventory.ip_utils import PREFIX_RE

router = APIRouter(prefix='/api/inventory', tags=['Asset Inventory'])

MASTER = 'inventory_master'
BASELINE = 'inventory_baseline'
ASSETS = 'inventory_assets'
IP = 'inventory_ip'
ALL_MENUS = (MASTER, BASELINE, ASSETS, IP)


async def _changed(*areas: str) -> None:
    """Tell connected clients which inventory areas changed so they can reload."""
    for area in areas:
        await emit_event(f'inventory.{area}.changed', {})


def require_any_inventory_read(user: User = Depends(get_current_user)) -> User:
    """Dropdown data may be read by anyone who can open at least one inventory screen."""
    if not any(has_permission(user, code, 'read') for code in ALL_MENUS):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='You do not have access to Asset Inventory.')
    return user


@router.get('/lookups')
def get_lookups(_actor: User = Depends(require_any_inventory_read), session: Session = Depends(get_session)) -> dict:
    return category_field_service.lookups(session)


# ---------- Master data ----------


@router.get('/master/{kind}')
def get_master(
    kind: str, _actor: User = Depends(require_permission(MASTER, 'read')), session: Session = Depends(get_session)
) -> list[dict]:
    return master_service.list_master(session, kind)


@router.post('/master/{kind}', status_code=status.HTTP_201_CREATED)
async def post_master(
    kind: str,
    payload: MasterIn,
    actor: User = Depends(require_permission(MASTER, 'write')),
    session: Session = Depends(get_session),
) -> dict:
    item = master_service.create_master(session, actor.id, kind, payload)
    await _changed('master')
    return master_service.master_dict(kind, item, 0)


@router.put('/master/{kind}/{item_id}')
async def put_master(
    kind: str,
    item_id: int,
    payload: MasterIn,
    actor: User = Depends(require_permission(MASTER, 'write')),
    session: Session = Depends(get_session),
) -> dict:
    item = master_service.update_master(session, actor.id, kind, item_id, payload)
    await _changed('master')
    return master_service.master_dict(kind, item, master_service.used_counts(session, kind).get(item_id, 0))


@router.delete('/master/{kind}/{item_id}', response_model=MessageResponse)
async def remove_master(
    kind: str,
    item_id: int,
    actor: User = Depends(require_permission(MASTER, 'write')),
    session: Session = Depends(get_session),
) -> MessageResponse:
    name = master_service.delete_master(session, actor.id, kind, item_id)
    await _changed('master')
    return MessageResponse(message=f'"{name}" deleted.')


@router.get('/vlan-prefix')
def get_vlan_prefix(
    _actor: User = Depends(require_permission(MASTER, 'read')), session: Session = Depends(get_session)
) -> dict:
    return {'prefix_base': master_service.get_vlan_prefix_base(session)}


@router.put('/vlan-prefix')
async def put_vlan_prefix(
    payload: VlanPrefixIn,
    actor: User = Depends(require_permission(MASTER, 'write')),
    session: Session = Depends(get_session),
) -> dict:
    value = master_service.set_vlan_prefix_base(session, actor.id, payload.prefix_base)
    await _changed('master')
    return {'prefix_base': value}


# ---------- Category fields (dynamic columns) ----------


@router.get('/categories/{category_id}/fields')
def get_category_fields(
    category_id: int,
    _actor: User = Depends(require_permission(MASTER, 'read')),
    session: Session = Depends(get_session),
) -> list[dict]:
    return category_field_service.list_fields(session, category_id)


@router.post('/categories/{category_id}/fields', status_code=status.HTTP_201_CREATED)
async def post_category_field(
    category_id: int,
    payload: CategoryFieldCreate,
    actor: User = Depends(require_permission(MASTER, 'write')),
    session: Session = Depends(get_session),
) -> dict:
    field = category_field_service.create_field(session, actor.id, category_id, payload)
    await _changed('master', 'asset')
    return category_field_service.field_dict(field)


@router.put('/categories/{category_id}/fields/{field_id}')
async def put_category_field(
    category_id: int,
    field_id: int,
    payload: CategoryFieldUpdate,
    actor: User = Depends(require_permission(MASTER, 'write')),
    session: Session = Depends(get_session),
) -> dict:
    field = category_field_service.update_field(session, actor.id, category_id, field_id, payload)
    await _changed('master', 'asset')
    return category_field_service.field_dict(field)


@router.delete('/categories/{category_id}/fields/{field_id}', response_model=MessageResponse)
async def remove_category_field(
    category_id: int,
    field_id: int,
    actor: User = Depends(require_permission(MASTER, 'write')),
    session: Session = Depends(get_session),
) -> MessageResponse:
    label, deactivated = category_field_service.delete_field(session, actor.id, category_id, field_id)
    await _changed('master', 'asset')
    if deactivated:
        return MessageResponse(message=f'"{label}" is used by existing assets, so it was deactivated (values are kept).')
    return MessageResponse(message=f'"{label}" deleted.')


# ---------- Baseline ----------


@router.get('/baseline/transactions')
def get_transactions(
    department_id: int | None = None,
    model_id: int | None = None,
    tx_type: str | None = None,
    search: str = '',
    _actor: User = Depends(require_permission(BASELINE, 'read')),
    session: Session = Depends(get_session),
) -> list[dict]:
    return baseline_service.list_transactions(session, department_id, model_id, tx_type, search)


@router.post('/baseline/transactions', status_code=status.HTTP_201_CREATED)
async def post_transaction(
    payload: TransactionIn,
    actor: User = Depends(require_permission(BASELINE, 'write')),
    session: Session = Depends(get_session),
) -> dict:
    tx = baseline_service.create_transaction(session, actor.id, payload)
    await _changed('baseline', 'asset', 'ip')
    return baseline_service.tx_dict(tx)


@router.put('/baseline/transactions/{tx_id}')
async def put_transaction(
    tx_id: int,
    payload: TransactionIn,
    actor: User = Depends(require_permission(BASELINE, 'write')),
    session: Session = Depends(get_session),
) -> dict:
    tx = baseline_service.update_transaction(session, actor.id, tx_id, payload)
    await _changed('baseline', 'asset', 'ip')
    return baseline_service.tx_dict(tx)


@router.delete('/baseline/transactions/{tx_id}', response_model=MessageResponse)
async def remove_transaction(
    tx_id: int,
    actor: User = Depends(require_permission(BASELINE, 'write')),
    session: Session = Depends(get_session),
) -> MessageResponse:
    label = baseline_service.delete_transaction(session, actor.id, tx_id)
    baseline_file_service.delete_tx_upload_dir(tx_id)
    await _changed('baseline', 'asset', 'ip')
    return MessageResponse(message=f'{label} deleted.')


@router.get('/baseline/matrix')
def get_matrix(
    _actor: User = Depends(require_permission(BASELINE, 'read')), session: Session = Depends(get_session)
) -> dict:
    return baseline_service.build_matrix(session)


@router.get('/baseline/export')
def export_baseline(
    actor: User = Depends(require_permission(BASELINE, 'read')), session: Session = Depends(get_session)
) -> Response:
    content = export_baseline_xlsx(
        baseline_service.build_matrix(session), baseline_service.list_transactions(session)
    )
    filename = f'asset-baseline-{date.today().isoformat()}.xlsx'
    record_audit(session, actor.id, 'inventory.baseline.exported', filename)
    session.commit()
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )


# ---------- Baseline attachments ----------


@router.post('/baseline/transactions/{tx_id}/files', status_code=status.HTTP_201_CREATED)
async def post_transaction_files(
    tx_id: int,
    files: list[UploadFile] = File(...),
    actor: User = Depends(require_permission(BASELINE, 'write')),
    session: Session = Depends(get_session),
) -> list[dict]:
    tx = baseline_service.get_tx_or_404(session, tx_id)
    saved = await baseline_file_service.upload_files(session, actor.id, tx, files)
    await _changed('baseline')
    return [baseline_service.file_dict(f) for f in saved]


@router.get('/baseline/transactions/{tx_id}/files/{file_id}/download')
def download_transaction_file(
    tx_id: int,
    file_id: int,
    _actor: User = Depends(require_permission(BASELINE, 'read')),
    session: Session = Depends(get_session),
) -> FileResponse:
    item = baseline_file_service.get_file_or_404(session, tx_id, file_id)
    # `filename` makes FileResponse send Content-Disposition: attachment (never rendered inline).
    return FileResponse(
        path=baseline_file_service.resolve_file_path(item),
        media_type=baseline_file_service.SAFE_CONTENT_TYPE,
        filename=item.original_name,
    )


@router.delete('/baseline/transactions/{tx_id}/files/{file_id}', response_model=MessageResponse)
async def remove_transaction_file(
    tx_id: int,
    file_id: int,
    actor: User = Depends(require_permission(BASELINE, 'write')),
    session: Session = Depends(get_session),
) -> MessageResponse:
    tx = baseline_service.get_tx_or_404(session, tx_id)
    name = baseline_file_service.delete_file(session, actor.id, tx, file_id)
    await _changed('baseline')
    return MessageResponse(message=f'File "{name}" deleted.')


# ---------- Asset List ----------


@router.get('/assets')
def get_assets(
    search: str = '',
    department_id: int | None = None,
    vlan_id: int | None = None,
    model_id: int | None = None,
    category_id: int | None = None,
    area: str | None = None,
    _actor: User = Depends(require_permission(ASSETS, 'read')),
    session: Session = Depends(get_session),
) -> list[dict]:
    return asset_service.list_assets(session, search, department_id, vlan_id, model_id, category_id, area)


@router.get('/assets/export')
def export_assets(
    search: str = '',
    department_id: int | None = None,
    vlan_id: int | None = None,
    model_id: int | None = None,
    category_id: int | None = None,
    area: str | None = None,
    actor: User = Depends(require_permission(ASSETS, 'read')),
    session: Session = Depends(get_session),
) -> Response:
    items = asset_service.list_assets(session, search, department_id, vlan_id, model_id, category_id, area)
    content = asset_export.export_assets_xlsx(
        session,
        items,
        category_id=category_id,
        exported_by=f'{actor.full_name} (@{actor.username})',
    )
    filename = f'asset-list-{date.today().isoformat()}.xlsx'
    record_audit(session, actor.id, 'inventory.assets.exported', filename, {'count': len(items)})
    session.commit()
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )


@router.put('/assets/{asset_id}')
async def put_asset(
    asset_id: int,
    payload: AssetUpdateIn,
    actor: User = Depends(require_permission(ASSETS, 'write')),
    session: Session = Depends(get_session),
) -> dict:
    asset = asset_service.update_asset(session, actor.id, asset_id, payload)
    await _changed('asset', 'ip')
    return asset_service.asset_dict(asset)


# ---------- IP Usage ----------


@router.get('/ip/overview')
def get_ip_overview(
    _actor: User = Depends(require_permission(IP, 'read')), session: Session = Depends(get_session)
) -> dict:
    return ip_service.ip_overview(session)


@router.get('/ip/export')
def export_ip_usage(
    prefix: str | None = None,
    actor: User = Depends(require_permission(IP, 'read')),
    session: Session = Depends(get_session),
) -> Response:
    if prefix and not PREFIX_RE.match(prefix):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Invalid prefix.')
    content = ip_export.export_ip_xlsx(session, prefix=prefix or None)
    filename = f'ip-usage-{prefix}.xlsx' if prefix else f'ip-usage-{date.today().isoformat()}.xlsx'
    record_audit(session, actor.id, 'inventory.ip.exported', filename, {'prefix': prefix or 'all'})
    session.commit()
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )


@router.get('/ip/subnet/{prefix}')
def get_ip_subnet(
    prefix: str, _actor: User = Depends(require_permission(IP, 'read')), session: Session = Depends(get_session)
) -> list[dict]:
    if not PREFIX_RE.match(prefix):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Invalid prefix.')
    return ip_service.subnet_detail(session, prefix)


@router.post('/ip/entries/bulk', status_code=status.HTTP_201_CREATED)
async def post_ip_entries_bulk(
    payload: IpBulkReserveIn,
    actor: User = Depends(require_permission(IP, 'write')),
    session: Session = Depends(get_session),
) -> dict:
    result = ip_service.bulk_create_entries(session, actor.id, payload)
    await _changed('ip')
    return result


@router.get('/ip/entries/{entry_id}')
def get_ip_entry(
    entry_id: int, _actor: User = Depends(require_permission(IP, 'read')), session: Session = Depends(get_session)
) -> dict:
    return ip_service.entry_dict(ip_service.get_entry_or_404(session, entry_id))


@router.post('/ip/entries', status_code=status.HTTP_201_CREATED)
async def post_ip_entry(
    payload: IpEntryIn,
    actor: User = Depends(require_permission(IP, 'write')),
    session: Session = Depends(get_session),
) -> dict:
    entry = ip_service.create_entry(session, actor.id, payload)
    await _changed('ip')
    return ip_service.entry_dict(entry)


@router.put('/ip/entries/{entry_id}')
async def put_ip_entry(
    entry_id: int,
    payload: IpEntryIn,
    actor: User = Depends(require_permission(IP, 'write')),
    session: Session = Depends(get_session),
) -> dict:
    entry = ip_service.update_entry(session, actor.id, entry_id, payload)
    await _changed('ip')
    return ip_service.entry_dict(entry)


@router.delete('/ip/entries/{entry_id}', response_model=MessageResponse)
async def remove_ip_entry(
    entry_id: int,
    actor: User = Depends(require_permission(IP, 'write')),
    session: Session = Depends(get_session),
) -> MessageResponse:
    ip = ip_service.delete_entry(session, actor.id, entry_id)
    await _changed('ip')
    return MessageResponse(message=f'IP entry {ip} deleted.')
