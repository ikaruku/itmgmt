"""Dynamic fields per category (e.g. Computer: CPU, RAM) and validation of asset attributes."""

import math
import re
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import InvAsset, InvCategory, InvCategoryField, InvDepartment, InvModel, InvVlan
from app.schemas.inventory import CategoryFieldCreate, CategoryFieldUpdate
from app.services.audit_service import record_audit
from app.services.inventory.common import get_stock_dept

MAX_TEXT_LENGTH = 255


def field_dict(field: InvCategoryField) -> dict:
    return {
        'id': field.id,
        'category_id': field.category_id,
        'key': field.key,
        'label': field.label,
        'field_type': field.field_type,
        'unit': field.unit or '',
        'options': field.options or [],
        'default_value': field.default_value or '',
        'is_required': field.is_required,
        'sort_order': field.sort_order,
        'is_active': field.is_active,
    }


def get_category_or_404(session: Session, category_id: int) -> InvCategory:
    category = session.get(InvCategory, category_id)
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Category not found.')
    return category


def get_field_or_404(session: Session, category_id: int, field_id: int) -> InvCategoryField:
    field = session.scalar(
        select(InvCategoryField).where(InvCategoryField.id == field_id, InvCategoryField.category_id == category_id)
    )
    if field is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Field not found.')
    return field


def list_fields(session: Session, category_id: int) -> list[dict]:
    get_category_or_404(session, category_id)
    stmt = (
        select(InvCategoryField)
        .where(InvCategoryField.category_id == category_id)
        .order_by(InvCategoryField.sort_order, InvCategoryField.id)
    )
    return [field_dict(f) for f in session.scalars(stmt).all()]


def _make_key(session: Session, category_id: int, label: str) -> str:
    """Build an immutable JSON key from the label, unique within the category."""
    base = re.sub(r'[^a-z0-9]+', '_', label.lower()).strip('_')[:34] or 'field'
    if not base[0].isalpha():
        base = f'f_{base}'
    taken = set(session.scalars(select(InvCategoryField.key).where(InvCategoryField.category_id == category_id)).all())
    key, n = base, 2
    while key in taken:
        key = f'{base}_{n}'
        n += 1
    return key


def _clean_options(field_type: str, options: list[str] | None) -> list[str] | None:
    if field_type != 'select':
        return None
    cleaned: list[str] = []
    for raw in options or []:
        value = re.sub(r'\s+', ' ', str(raw)).strip()
        if value and value not in cleaned:
            cleaned.append(value[:80])
    if not cleaned:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='A select field needs at least one option.')
    if len(cleaned) > 50:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='A select field supports up to 50 options.')
    return cleaned


def _clean_label(label: str) -> str:
    cleaned = re.sub(r'\s+', ' ', label).strip()
    if not cleaned:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Label is required.')
    return cleaned


def _assert_label_free(session: Session, category_id: int, label: str, exclude_id: int | None = None) -> None:
    clash = session.scalar(
        select(InvCategoryField).where(
            InvCategoryField.category_id == category_id,
            func.lower(InvCategoryField.label) == label.lower(),
            InvCategoryField.id != (exclude_id or 0),
        )
    )
    if clash:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Field '{label}' already exists in this category.")


def _normalize_default(field_type: str, label: str, options: list[str] | None, raw) -> str | None:
    """Validate and convert an optional default value to string storage."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    temp = InvCategoryField(label=f'Default for {label}', field_type=field_type, options=options)
    val = _normalize_value(temp, raw)
    return None if val is None else str(val)


def create_field(session: Session, actor_id: int, category_id: int, payload: CategoryFieldCreate) -> InvCategoryField:
    category = get_category_or_404(session, category_id)
    label = _clean_label(payload.label)
    _assert_label_free(session, category_id, label)
    options = _clean_options(payload.field_type, payload.options)
    default_val = _normalize_default(payload.field_type, label, options, payload.default_value)
    next_order = session.scalar(
        select(func.coalesce(func.max(InvCategoryField.sort_order), 0)).where(InvCategoryField.category_id == category_id)
    )
    field = InvCategoryField(
        category_id=category_id,
        key=_make_key(session, category_id, label),
        label=label,
        field_type=payload.field_type,
        unit=(payload.unit or '').strip() or None if payload.field_type == 'number' else None,
        options=options,
        default_value=default_val,
        is_required=payload.is_required,
        sort_order=payload.sort_order if payload.sort_order is not None else (next_order or 0) + 1,
        is_active=True,
    )
    session.add(field)
    session.flush()
    record_audit(session, actor_id, 'inventory.category_field.created', f'{category.name} / {label}', {'key': field.key})
    session.commit()
    return field


def update_field(
    session: Session, actor_id: int, category_id: int, field_id: int, payload: CategoryFieldUpdate
) -> InvCategoryField:
    category = get_category_or_404(session, category_id)
    field = get_field_or_404(session, category_id, field_id)
    label = _clean_label(payload.label)
    _assert_label_free(session, category_id, label, field_id)
    options = _clean_options(field.field_type, payload.options)
    default_val = _normalize_default(field.field_type, label, options, payload.default_value)
    field.label = label
    field.unit = (payload.unit or '').strip() or None if field.field_type == 'number' else None
    field.options = options
    field.default_value = default_val
    field.is_required = payload.is_required
    field.sort_order = payload.sort_order
    field.is_active = payload.is_active
    record_audit(session, actor_id, 'inventory.category_field.updated', f'{category.name} / {label}', {'key': field.key})
    session.commit()
    return field


def delete_field(session: Session, actor_id: int, category_id: int, field_id: int) -> tuple[str, bool]:
    """Delete a field. If assets already hold a value for it the field is only deactivated (data is kept).

    Returns (label, deactivated_only).
    """
    category = get_category_or_404(session, category_id)
    field = get_field_or_404(session, category_id, field_id)
    in_use = session.scalar(
        select(func.count())
        .select_from(InvAsset)
        .join(InvModel, InvAsset.model_id == InvModel.id)
        .where(InvModel.category_id == category_id, InvAsset.attributes.has_key(field.key))
    )
    label = field.label
    if in_use:
        field.is_active = False
        deactivated = True
    else:
        session.delete(field)
        deactivated = False
    record_audit(
        session,
        actor_id,
        'inventory.category_field.deactivated' if deactivated else 'inventory.category_field.deleted',
        f'{category.name} / {label}',
        {'key': field.key, 'assets_with_value': in_use},
    )
    session.commit()
    return label, deactivated


# ---------- asset attribute validation ----------


def _normalize_value(field: InvCategoryField, raw):
    """Return the cleaned value for one field, or None when the value is empty."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    label = field.label
    if field.field_type == 'text':
        text = str(raw).strip()
        if len(text) > MAX_TEXT_LENGTH:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"'{label}' is too long (max {MAX_TEXT_LENGTH}).")
        return text
    if field.field_type == 'number':
        if isinstance(raw, bool):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"'{label}' must be a number.")
        try:
            number = float(str(raw).strip().replace(',', '.')) if isinstance(raw, str) else float(raw)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"'{label}' must be a number.") from exc
        if not math.isfinite(number):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"'{label}' must be a number.")
        return int(number) if number.is_integer() else number
    if field.field_type == 'select':
        value = str(raw).strip()
        if value not in (field.options or []):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"'{label}' must be one of the listed options.")
        return value
    if field.field_type == 'date':
        try:
            return date.fromisoformat(str(raw).strip()).isoformat()
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"'{label}' must be a date (YYYY-MM-DD).") from exc
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unsupported field type for '{label}'.")


def default_attributes_for_model(session: Session, model_id: int | None) -> dict:
    """Return initial dynamic attribute values configured as defaults for the model's category."""
    if not model_id:
        return {}
    model = session.get(InvModel, model_id)
    if not model or not model.category_id:
        return {}
    fields = session.scalars(
        select(InvCategoryField).where(
            InvCategoryField.category_id == model.category_id,
            InvCategoryField.is_active.is_(True),
            InvCategoryField.default_value.is_not(None),
        )
    ).all()
    defaults: dict = {}
    for f in fields:
        val = _normalize_value(f, f.default_value)
        if val is not None:
            defaults[f.key] = val
    return defaults


def validate_attributes(session: Session, model_id: int | None, submitted: dict, existing: dict | None = None) -> dict:
    """Validate submitted dynamic values against the active fields of the model's category.

    Values of fields that are not active for the current category are kept untouched (hidden, not deleted).
    """
    existing = dict(existing or {})
    fields: list[InvCategoryField] = []
    if model_id:
        model = session.scalar(select(InvModel).where(InvModel.id == model_id))
        if model and model.category_id:
            fields = list(
                session.scalars(
                    select(InvCategoryField).where(
                        InvCategoryField.category_id == model.category_id, InvCategoryField.is_active.is_(True)
                    )
                ).all()
            )
    by_key = {f.key: f for f in fields}
    if submitted and not fields:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The selected model's category has no dynamic fields. Choose a model with a category first.",
        )

    result = {k: v for k, v in existing.items() if k not in by_key}  # hidden values stay
    for key, raw in (submitted or {}).items():
        field = by_key.get(key)
        if field is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown field '{key}' for this category.")
        value = _normalize_value(field, raw)
        if value is not None:
            result[key] = value
    for field in fields:
        if field.is_required and field.key not in result:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"'{field.label}' is required.")
    return result


# ---------- lookups for dropdowns ----------


def lookups(session: Session) -> dict:
    """Master data needed by the Baseline, Asset List and IP Usage screens (read-only)."""
    get_stock_dept(session)
    categories = session.scalars(
        select(InvCategory).options(selectinload(InvCategory.fields)).order_by(InvCategory.name)
    ).all()
    models = session.scalars(select(InvModel).options(selectinload(InvModel.category)).order_by(InvModel.name)).all()
    return {
        'departments': [
            {'id': d.id, 'name': d.name, 'is_stock': d.is_stock}
            for d in session.scalars(select(InvDepartment).order_by(InvDepartment.name)).all()
        ],
        'categories': [
            {'id': c.id, 'name': c.name, 'fields': [field_dict(f) for f in c.fields if f.is_active]} for c in categories
        ],
        'models': [
            {'id': m.id, 'name': m.name, 'category_id': m.category_id, 'category': m.category.name if m.category else ''}
            for m in models
        ],
        'vlans': [
            {'id': v.id, 'name': v.name, 'vlan_no': v.vlan_no or '', 'prefix': v.prefix or ''}
            for v in session.scalars(select(InvVlan).order_by(InvVlan.name)).all()
        ],
    }
