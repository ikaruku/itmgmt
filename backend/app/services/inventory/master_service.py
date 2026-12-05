"""Master data: departments, categories, models, VLANs."""

from collections import Counter
import re

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import InvAsset, InvCategory, InvDepartment, InvModel, InvSetting, InvTransaction, InvVlan
from app.schemas.inventory import MasterIn
from app.services.audit_service import record_audit
from app.services.inventory.common import get_stock_dept
from app.services.inventory.ip_service import vlan_ip_stats
from app.services.inventory.ip_utils import PREFIX_RE, subnet_title

MASTER_MODELS = {
    'departments': InvDepartment,
    'categories': InvCategory,
    'models': InvModel,
    'vlans': InvVlan,
}


def _model_for(kind: str):
    model = MASTER_MODELS.get(kind)
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Unknown master data type.')
    return model


def used_counts(session: Session, kind: str) -> Counter:
    """How many records use each master item (assets + transactions, or models for categories)."""
    used: Counter = Counter()

    def add(column) -> None:
        for key, count in session.execute(select(column, func.count()).group_by(column)).all():
            if key is not None:
                used[key] += count

    if kind == 'departments':
        add(InvAsset.department_id)
        add(InvTransaction.from_dept_id)
        add(InvTransaction.to_dept_id)
    elif kind == 'categories':
        add(InvModel.category_id)
    elif kind == 'models':
        add(InvAsset.model_id)
        add(InvTransaction.model_id)
    elif kind == 'vlans':
        add(InvAsset.vlan_id)
    return used


def master_dict(kind: str, item, used: int, ip_stats: dict | None = None, field_count: int = 0) -> dict:
    data: dict = {'id': item.id, 'name': item.name, 'used': used}
    if kind == 'departments':
        data['is_stock'] = bool(item.is_stock)
    elif kind == 'categories':
        data['field_count'] = field_count
    elif kind == 'models':
        data['category_id'] = item.category_id
        data['category'] = item.category.name if item.category else ''
    elif kind == 'vlans':
        data['note'] = item.note or ''
        data['vlan_no'] = item.vlan_no or ''
        data['prefix'] = item.prefix or ''
        data['sheet_name'] = subnet_title(item.prefix, item.name) if item.prefix else ''
        if item.prefix:
            assets, manual = (ip_stats or {}).get(item.prefix, (0, 0))
            data.update(ip_assets=assets, ip_manual=manual, ip_total=assets + manual, ip_free=254 - assets - manual)
        else:
            data.update(ip_assets=None, ip_manual=None, ip_total=None, ip_free=None)
    return data


def list_master(session: Session, kind: str) -> list[dict]:
    if kind == 'departments':
        get_stock_dept(session)
    model = _model_for(kind)
    stmt = select(model).order_by(model.name)
    if kind == 'models':
        stmt = stmt.options(joinedload(InvModel.category))
    used = used_counts(session, kind)
    stats = vlan_ip_stats(session) if kind == 'vlans' else None
    field_counts: dict[int, int] = {}
    if kind == 'categories':
        from app.models import InvCategoryField

        field_counts = dict(
            session.execute(
                select(InvCategoryField.category_id, func.count())
                .where(InvCategoryField.is_active.is_(True))
                .group_by(InvCategoryField.category_id)
            ).all()
        )
    return [
        master_dict(kind, item, used.get(item.id, 0), stats, field_counts.get(item.id, 0))
        for item in session.scalars(stmt).unique().all()
    ]


def get_master_or_404(session: Session, kind: str, item_id: int):
    item = session.get(_model_for(kind), item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Record not found.')
    return item


def _apply(session: Session, kind: str, item, payload: MasterIn) -> None:
    model = _model_for(kind)
    name = re.sub(r'\s+', ' ', payload.name).strip()
    if not name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Name is required.')
    clash = session.scalar(
        select(model).where(func.lower(model.name) == name.lower(), model.id != (item.id or 0))
    )
    if clash:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"'{name}' already exists.")
    item.name = name

    if kind == 'vlans':
        item.note = (payload.note or '').strip() or None
        item.vlan_no = (payload.vlan_no or '').strip() or None
        prefix = (payload.prefix or '').strip()
        if prefix:
            if not PREFIX_RE.match(prefix):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Prefix must be 3 octets, e.g. 10.37.21.')
            taken = session.scalar(select(InvVlan).where(InvVlan.prefix == prefix, InvVlan.id != (item.id or 0)))
            if taken:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f'Prefix {prefix} is already used by another VLAN.')
        item.prefix = prefix or None
    elif kind == 'models':
        if payload.category_id and session.get(InvCategory, payload.category_id) is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Invalid category.')
        item.category_id = payload.category_id


def create_master(session: Session, actor_id: int, kind: str, payload: MasterIn):
    item = _model_for(kind)()
    _apply(session, kind, item, payload)
    session.add(item)
    session.flush()
    record_audit(session, actor_id, f'inventory.{kind}.created', item.name, {'id': item.id})
    session.commit()
    return item


def update_master(session: Session, actor_id: int, kind: str, item_id: int, payload: MasterIn):
    item = get_master_or_404(session, kind, item_id)
    old_name = item.name
    _apply(session, kind, item, payload)
    record_audit(session, actor_id, f'inventory.{kind}.updated', item.name, {'id': item.id, 'old_name': old_name})
    session.commit()
    return item


def delete_master(session: Session, actor_id: int, kind: str, item_id: int) -> str:
    item = get_master_or_404(session, kind, item_id)
    in_use = used_counts(session, kind).get(item_id, 0)
    if in_use:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"'{item.name}' is still used by {in_use} record(s) and cannot be deleted.",
        )
    if kind == 'departments' and item.is_stock:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Location 'Stock in IT' is used by the system and cannot be deleted.",
        )
    name = item.name
    session.delete(item)
    record_audit(session, actor_id, f'inventory.{kind}.deleted', name, {'id': item_id})
    session.commit()
    return name


VLAN_PREFIX_KEY = 'vlan_prefix_base'
DEFAULT_PREFIX_BASE = '10.37'


def get_vlan_prefix_base(session: Session) -> str:
    """Return the configured 2-octet VLAN prefix base, or infer from existing VLANs."""
    setting = session.get(InvSetting, VLAN_PREFIX_KEY)
    if setting and setting.value:
        return setting.value
    counts: Counter = Counter()
    for (prefix,) in session.execute(select(InvVlan.prefix).where(InvVlan.prefix.is_not(None))).all():
        counts['.'.join(prefix.split('.')[:2])] += 1
    return counts.most_common(1)[0][0] if counts else DEFAULT_PREFIX_BASE


def set_vlan_prefix_base(session: Session, actor_id: int, raw: str) -> str:
    cleaned = raw.strip()
    parts = cleaned.split('.')
    if len(parts) != 2 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Prefix base must be 2 octets between 0 and 255, e.g. 10.37 or 192.168.',
        )
    normalized = f'{int(parts[0])}.{int(parts[1])}'
    setting = session.get(InvSetting, VLAN_PREFIX_KEY)
    if setting is None:
        session.add(InvSetting(key=VLAN_PREFIX_KEY, value=normalized))
    else:
        setting.value = normalized
    record_audit(session, actor_id, 'inventory.vlan_prefix.updated', normalized)
    session.commit()
    return normalized
