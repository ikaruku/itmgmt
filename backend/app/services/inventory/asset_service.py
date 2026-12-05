"""Asset List: query and device/user detail updates (assets are populated by Baseline Transfer)."""

from fastapi import HTTPException, status
from sqlalchemy import Select, String, cast, select
from sqlalchemy.orm import Session, joinedload

from app.models import InvAsset, InvModel, InvVlan
from app.schemas.inventory import AssetUpdateIn
from app.services.audit_service import record_audit
from app.services.inventory.category_field_service import validate_attributes
from app.services.inventory.ip_utils import parse_ip


def _asset_stmt() -> Select:
    return select(InvAsset).options(
        joinedload(InvAsset.department),
        joinedload(InvAsset.vlan),
        joinedload(InvAsset.model).joinedload(InvModel.category),
    )


def asset_dict(asset: InvAsset) -> dict:
    category = asset.model.category if asset.model else None
    return {
        'id': asset.id,
        'asset_code': asset.asset_code,
        'area': asset.area or '',
        'department_id': asset.department_id,
        'department': asset.department.name if asset.department else '',
        'vlan_id': asset.vlan_id,
        'vlan': asset.vlan.name if asset.vlan else '',
        'model_id': asset.model_id,
        'model': asset.model.name if asset.model else '',
        'category_id': category.id if category else None,
        'category': category.name if category else '',
        'user_name': asset.user_name or '',
        'ad_user': asset.ad_user or '',
        'ip_address': asset.ip_address or '',
        'attributes': asset.attributes or {},
    }


def _eq_or_null(stmt: Select, column, value: int) -> Select:
    """value == 0 means 'empty' (NULL)."""
    return stmt.where(column.is_(None)) if value == 0 else stmt.where(column == value)


def list_assets(
    session: Session,
    search: str = '',
    department_id: int | None = None,
    vlan_id: int | None = None,
    model_id: int | None = None,
    category_id: int | None = None,
    area: str | None = None,
) -> list[dict]:
    stmt = _asset_stmt()
    search = (search or '').strip()
    if search:
        like = f'%{search}%'
        stmt = stmt.where(
            InvAsset.asset_code.ilike(like)
            | InvAsset.user_name.ilike(like)
            | InvAsset.ad_user.ilike(like)
            | InvAsset.ip_address.ilike(like)
            | cast(InvAsset.attributes, String).ilike(like)
        )
    for column, value in (
        (InvAsset.department_id, department_id),
        (InvAsset.vlan_id, vlan_id),
        (InvAsset.model_id, model_id),
    ):
        if value is not None:
            stmt = _eq_or_null(stmt, column, value)
    if category_id is not None:
        if category_id == 0:
            stmt = stmt.where(InvAsset.model_id.is_(None))
        else:
            model_ids = select(InvModel.id).where(InvModel.category_id == category_id)
            stmt = stmt.where(InvAsset.model_id.in_(model_ids))
    if area is not None:
        stmt = stmt.where(InvAsset.area.is_(None)) if area == '' else stmt.where(InvAsset.area == area)
    return [asset_dict(a) for a in session.scalars(stmt.order_by(InvAsset.id)).unique().all()]


def get_asset_or_404(session: Session, asset_id: int) -> InvAsset:
    asset = session.scalar(_asset_stmt().where(InvAsset.id == asset_id))
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Asset not found.')
    return asset


def _clean(session: Session, payload: AssetUpdateIn) -> dict:
    if payload.vlan_id and session.get(InvVlan, payload.vlan_id) is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Invalid VLAN.')
    data = payload.model_dump(exclude={'attributes'})
    for key, value in data.items():
        if isinstance(value, str):
            data[key] = value.strip() or None
    if data['ip_address'] and not parse_ip(data['ip_address']):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Invalid IP (must be a.b.c.d with last octet 1-254).',
        )
    return data


def update_asset(session: Session, actor_id: int, asset_id: int, payload: AssetUpdateIn) -> InvAsset:
    asset = get_asset_or_404(session, asset_id)
    data = _clean(session, payload)
    attributes = validate_attributes(session, asset.model_id, payload.attributes, asset.attributes)
    code = data.pop('asset_code') or asset.asset_code
    if session.scalar(select(InvAsset.id).where(InvAsset.asset_code == code, InvAsset.id != asset_id)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail='Asset code already exists.')
    asset.asset_code = code
    asset.attributes = attributes
    for key, value in data.items():
        setattr(asset, key, value)
    record_audit(session, actor_id, 'inventory.asset.updated', asset.asset_code, {'id': asset.id})
    session.commit()
    return get_asset_or_404(session, asset_id)
