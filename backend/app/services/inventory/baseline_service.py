"""Asset Baseline: Purchase, Transfer, Return transactions, balances and matrix (models down, departments across)."""

from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import InvAsset, InvDepartment, InvModel, InvTransaction, InvTransactionFile
from app.models.inventory import TX_TYPES_WITH_FILES
from app.schemas.inventory import TransactionIn
from app.services.audit_service import record_audit
from app.services.inventory.category_field_service import default_attributes_for_model
from app.services.inventory.common import calc_balances, get_stock_dept, next_asset_codes

TX_LABELS = {
    'purchase': 'Purchase',
    'transfer': 'Transfer',
    'return': 'Return',
}


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


# ---------- serialisation ----------


def file_dict(item) -> dict:
    uploader = item.uploader
    return {
        'id': item.id,
        'transaction_id': item.transaction_id,
        'original_name': item.original_name,
        'content_type': item.content_type,
        'size_bytes': item.size_bytes,
        'uploader': uploader.full_name if uploader else '',
        'created_at': item.created_at.isoformat() if item.created_at else None,
    }


def tx_dict(tx: InvTransaction) -> dict:
    return {
        'id': tx.id,
        'tx_date': tx.tx_date.isoformat(),
        'tx_type': tx.tx_type,
        'from_dept_id': tx.from_dept_id,
        'from': (tx.from_dept.name if tx.from_dept else tx.source_name) or '',
        'source_name': tx.source_name or '',
        'to_dept_id': tx.to_dept_id,
        'to': tx.to_dept.name if tx.to_dept else '',
        'model_id': tx.model_id,
        'model': tx.model.name,
        'category': tx.model.category.name if tx.model.category else '',
        'qty': tx.qty,
        'reference': tx.reference or '',
        'notes': tx.notes or '',
        'supports_files': tx.tx_type in TX_TYPES_WITH_FILES,
        'files': [file_dict(f) for f in tx.files],
    }


def _tx_stmt():
    return select(InvTransaction).options(
        joinedload(InvTransaction.from_dept),
        joinedload(InvTransaction.to_dept),
        joinedload(InvTransaction.model).joinedload(InvModel.category),
        selectinload(InvTransaction.files).selectinload(InvTransactionFile.uploader),
    )


def get_tx_or_404(session: Session, tx_id: int) -> InvTransaction:
    tx = session.scalar(_tx_stmt().where(InvTransaction.id == tx_id))
    if tx is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Transaction not found.')
    return tx


def list_transactions(
    session: Session,
    department_id: int | None = None,
    model_id: int | None = None,
    tx_type: str | None = None,
    search: str = '',
) -> list[dict]:
    stmt = _tx_stmt()
    if department_id:
        stmt = stmt.where((InvTransaction.from_dept_id == department_id) | (InvTransaction.to_dept_id == department_id))
    if model_id:
        stmt = stmt.where(InvTransaction.model_id == model_id)
    if tx_type:
        stmt = stmt.where(InvTransaction.tx_type == tx_type)
    if search.strip():
        like = f'%{search.strip()}%'
        stmt = stmt.where(
            InvTransaction.reference.ilike(like)
            | InvTransaction.notes.ilike(like)
            | InvTransaction.source_name.ilike(like)
        )
    stmt = stmt.order_by(InvTransaction.tx_date.desc(), InvTransaction.id.desc())
    return [tx_dict(t) for t in session.scalars(stmt).unique().all()]


# ---------- validation & Asset List sync ----------


def _resolve_direction(session: Session, payload: TransactionIn) -> tuple[int | None, int]:
    """Purchase -> always goes into Stock in IT.
    Transfer -> from Stock in IT (default) or another department to a non-stock department.
    Return   -> from a non-stock department back into Stock in IT.
    """
    kind, from_id, to_id = payload.tx_type, payload.from_dept_id, payload.to_dept_id
    stock_id = get_stock_dept(session).id

    if kind == 'purchase':
        from_id, to_id = None, stock_id
    elif kind == 'transfer':
        from_id = from_id or stock_id
        if not to_id or to_id == stock_id:
            raise _bad_request('Transfer needs a destination department (other than Stock in IT).')
    elif kind == 'return':
        if not from_id or from_id == stock_id:
            raise _bad_request('Return needs a source department (other than Stock in IT).')
        to_id = stock_id
    else:
        raise _bad_request('Invalid transaction type.')

    if from_id and from_id == to_id:
        raise _bad_request('Source and destination cannot be the same.')
    for dept_id in (from_id, to_id):
        if dept_id and session.get(InvDepartment, dept_id) is None:
            raise _bad_request('Invalid department.')
    if session.get(InvModel, payload.model_id) is None:
        raise _bad_request('Invalid model.')
    return from_id, to_id


def _is_empty(asset: InvAsset, defaults: dict | None = None) -> bool:
    attrs = asset.attributes or {}
    return (
        asset.user_name is None
        and asset.ad_user is None
        and asset.ip_address is None
        and asset.area is None
        and asset.vlan_id is None
        and (not attrs or (defaults is not None and attrs == defaults))
    )


def _empty_placeholders(session: Session, dept_id: int, model_id: int, defaults: dict | None = None) -> list[InvAsset]:
    """Unfilled Asset List rows (newest first), including untouched rows that only hold category defaults."""
    if defaults is None:
        defaults = default_attributes_for_model(session, model_id)
    stmt = (
        select(InvAsset)
        .where(
            InvAsset.department_id == dept_id,
            InvAsset.model_id == model_id,
            InvAsset.user_name.is_(None),
            InvAsset.ad_user.is_(None),
            InvAsset.ip_address.is_(None),
            InvAsset.area.is_(None),
            InvAsset.vlan_id.is_(None),
        )
        .order_by(InvAsset.id.desc())
    )
    return [a for a in session.scalars(stmt).all() if _is_empty(a, defaults)]


def _assert_nonneg_balances(session: Session, balances: dict, model_ids: set[int]) -> None:
    for (dept_id, model_id), value in balances.items():
        if model_id not in model_ids or value >= 0:
            continue
        dept, model = session.get(InvDepartment, dept_id), session.get(InvModel, model_id)
        raise _bad_request(
            f"Stock at '{dept.name}' for model '{model.name}' would become {value} (insufficient). "
            'Please check other transactions.'
        )


def _move_assets_between_depts(session: Session, from_id: int, to_id: int, model_id: int, qty: int) -> None:
    """When transferring between two non-stock departments, move `qty` existing assets across (empty ones first)."""
    defaults = default_attributes_for_model(session, model_id)
    assets = list(
        session.scalars(
            select(InvAsset)
            .where(InvAsset.department_id == from_id, InvAsset.model_id == model_id)
            .order_by(InvAsset.id.desc())
        ).all()
    )
    ordered = sorted(assets, key=lambda a: 0 if _is_empty(a, defaults) else 1)
    for asset in ordered[:qty]:
        asset.department_id = to_id


def _reconcile_assets(
    session: Session,
    balances: dict,
    model_ids: set[int],
    dept_filter: set[int | None] | None = None,
) -> None:
    """Keep Asset List rows in sync with non-stock department balances for all affected models."""
    stock_ids = set(session.scalars(select(InvDepartment.id).where(InvDepartment.is_stock.is_(True))).all())
    keys = {(d, m) for (d, m) in balances if m in model_ids and d not in stock_ids}
    keys |= {
        (d, m)
        for d, m in session.execute(select(InvAsset.department_id, InvAsset.model_id).distinct()).all()
        if d and m and m in model_ids and d not in stock_ids
    }
    if dept_filter is not None:
        keys |= {(d, m) for d in dept_filter if d and d not in stock_ids for m in model_ids}

    defaults_cache: dict[int, dict] = {}
    to_add: list[tuple[int, int]] = []
    for dept_id, model_id in sorted(keys):
        target_qty = balances.get((dept_id, model_id), 0)
        current_count = session.scalar(
            select(func.count()).select_from(InvAsset).where(
                InvAsset.department_id == dept_id, InvAsset.model_id == model_id
            )
        )
        if model_id not in defaults_cache:
            defaults_cache[model_id] = default_attributes_for_model(session, model_id)
        if current_count > target_qty:
            excess = current_count - target_qty
            empties = _empty_placeholders(session, dept_id, model_id, defaults_cache[model_id])
            if len(empties) < excess:
                dept, model = session.get(InvDepartment, dept_id), session.get(InvModel, model_id)
                raise _bad_request(
                    f"Cannot reduce '{dept.name}' ({model.name}) baseline to {target_qty} because "
                    f'{current_count - len(empties)} asset(s) still have details in Asset List. '
                    'Clear the asset details first.'
                )
            for asset in empties[:excess]:
                session.delete(asset)
        elif target_qty > current_count:
            to_add.extend([(dept_id, model_id)] * (target_qty - current_count))

    if to_add:
        for code, (dept_id, model_id) in zip(next_asset_codes(session, len(to_add)), to_add, strict=True):
            session.add(
                InvAsset(
                    asset_code=code,
                    department_id=dept_id,
                    model_id=model_id,
                    attributes=dict(defaults_cache.get(model_id) or {}),
                )
            )


# ---------- CRUD ----------


def _values(payload: TransactionIn, from_id: int | None, to_id: int) -> dict:
    return {
        'tx_date': payload.tx_date or date.today(),
        'tx_type': payload.tx_type,
        'from_dept_id': from_id,
        'to_dept_id': to_id,
        'source_name': (payload.source_name or '').strip() or None if payload.tx_type == 'purchase' else None,
        'model_id': payload.model_id,
        'qty': payload.qty,
        'reference': (payload.reference or '').strip() or None,
        'notes': (payload.notes or '').strip() or None,
    }


def create_transaction(session: Session, actor_id: int, payload: TransactionIn) -> InvTransaction:
    from_id, to_id = _resolve_direction(session, payload)
    stock_id = get_stock_dept(session).id
    balances = calc_balances(session, extra=(from_id, to_id, payload.model_id, payload.qty))
    _assert_nonneg_balances(session, balances, {payload.model_id})

    try:
        # Transfer between non-stock departments moves existing assets across before reconciling totals.
        if payload.tx_type == 'transfer' and from_id and from_id != stock_id and to_id != stock_id:
            _move_assets_between_depts(session, from_id, to_id, payload.model_id, payload.qty)

        _reconcile_assets(session, balances, {payload.model_id}, dept_filter={from_id, to_id})
        tx = InvTransaction(created_by=actor_id, **_values(payload, from_id, to_id))
        session.add(tx)
        session.flush()
        record_audit(
            session,
            actor_id,
            'inventory.transaction.created',
            f'{TX_LABELS[tx.tx_type]} #{tx.id}',
            {'id': tx.id, 'model_id': tx.model_id, 'qty': tx.qty},
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    return get_tx_or_404(session, tx.id)


def update_transaction(session: Session, actor_id: int, tx_id: int, payload: TransactionIn) -> InvTransaction:
    tx = get_tx_or_404(session, tx_id)
    from_id, to_id = _resolve_direction(session, payload)
    balances = calc_balances(session, exclude_id=tx_id, extra=(from_id, to_id, payload.model_id, payload.qty))
    affected_models = {payload.model_id, tx.model_id}
    _assert_nonneg_balances(session, balances, affected_models)
    try:
        _reconcile_assets(
            session,
            balances,
            affected_models,
            dept_filter={tx.from_dept_id, tx.to_dept_id, from_id, to_id},
        )
        for key, value in _values(payload, from_id, to_id).items():
            setattr(tx, key, value)
        record_audit(
            session,
            actor_id,
            'inventory.transaction.updated',
            f'{TX_LABELS[tx.tx_type]} #{tx.id}',
            {'id': tx.id, 'model_id': tx.model_id, 'qty': tx.qty},
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    return get_tx_or_404(session, tx_id)


def delete_transaction(session: Session, actor_id: int, tx_id: int) -> str:
    tx = get_tx_or_404(session, tx_id)
    stock_id = get_stock_dept(session).id
    balances = calc_balances(session, exclude_id=tx_id)
    _assert_nonneg_balances(session, balances, {tx.model_id})
    label = f'{TX_LABELS[tx.tx_type]} #{tx.id}'
    try:
        if tx.tx_type == 'transfer' and tx.from_dept_id and tx.from_dept_id != stock_id and tx.to_dept_id:
            _move_assets_between_depts(session, tx.to_dept_id, tx.from_dept_id, tx.model_id, tx.qty)
        _reconcile_assets(session, balances, {tx.model_id}, dept_filter={tx.from_dept_id, tx.to_dept_id})
        session.delete(tx)
        record_audit(session, actor_id, 'inventory.transaction.deleted', label, {'id': tx_id})
        session.commit()
    except Exception:
        session.rollback()
        raise
    return label


# ---------- matrix ----------


def build_matrix(session: Session) -> dict:
    """Rows = models, columns = departments. Stock in IT is shown as its own column after Sub Total."""
    balances = calc_balances(session)
    depts = {d.id: d for d in session.scalars(select(InvDepartment)).all()}
    stock_ids = {i for i, d in depts.items() if d.is_stock}
    model_ids = {m for (_, m) in balances} | set(session.scalars(select(InvTransaction.model_id).distinct()).all())
    models = {
        m.id: m
        for m in session.scalars(select(InvModel).options(joinedload(InvModel.category))).unique().all()
        if m.id in model_ids
    }
    dept_ids = sorted({d for (d, _) in balances if d not in stock_ids}, key=lambda i: depts[i].name.lower())
    ordered = sorted(models.values(), key=lambda m: ((m.category.name if m.category else '~').lower(), m.name.lower()))

    rows = []
    for model in ordered:
        values = [balances.get((d, model.id), 0) for d in dept_ids]
        stock = sum(balances.get((s, model.id), 0) for s in stock_ids)
        rows.append(
            {
                'model_id': model.id,
                'name': model.name,
                'category_id': model.category_id,
                'category': model.category.name if model.category else '',
                'values': values,
                'subtotal': sum(values),
                'stock': stock,
                'total': sum(values) + stock,
            }
        )
    dept_totals = [sum(r['values'][i] for r in rows) for i in range(len(dept_ids))]
    return {
        'departments': [{'id': d, 'name': depts[d].name} for d in dept_ids],
        'rows': rows,
        'dept_totals': dept_totals,
        'subtotal': sum(dept_totals),
        'stock': sum(r['stock'] for r in rows),
        'total': sum(r['total'] for r in rows),
        'stock_dept_id': next(iter(stock_ids), None),
    }
