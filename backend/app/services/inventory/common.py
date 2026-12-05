"""Helpers shared by several inventory services."""

from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import InvAsset, InvDepartment, InvTransaction

STOCK_NAME = 'Stock in IT'


def get_stock_dept(session: Session) -> InvDepartment:
    """Return the system stock location, creating it when missing."""
    dept = session.scalar(select(InvDepartment).where(InvDepartment.is_stock.is_(True)))
    if dept is None:
        dept = session.scalar(select(InvDepartment).where(func.lower(InvDepartment.name) == STOCK_NAME.lower()))
        if dept is not None:
            dept.is_stock = True
        else:
            dept = InvDepartment(name=STOCK_NAME, is_stock=True)
            session.add(dept)
        session.flush()
    return dept


def calc_balances(
    session: Session,
    exclude_id: int | None = None,
    extra: tuple[int | None, int | None, int, int] | None = None,
) -> dict[tuple[int, int], int]:
    """Balance per (department_id, model_id) = total in - total out over all transactions.

    `exclude_id` ignores one transaction; `extra` = (from, to, model, qty) simulates one more transaction.
    """
    balances: dict[tuple[int, int], int] = defaultdict(int)
    rows = session.execute(
        select(
            InvTransaction.id,
            InvTransaction.from_dept_id,
            InvTransaction.to_dept_id,
            InvTransaction.model_id,
            InvTransaction.qty,
        )
    ).all()
    for tx_id, from_id, to_id, model_id, qty in rows:
        if tx_id == exclude_id:
            continue
        if from_id:
            balances[(from_id, model_id)] -= qty
        if to_id:
            balances[(to_id, model_id)] += qty
    if extra:
        from_id, to_id, model_id, qty = extra
        if from_id:
            balances[(from_id, model_id)] -= qty
        if to_id:
            balances[(to_id, model_id)] += qty
    return balances


def next_asset_codes(session: Session, count: int) -> list[str]:
    """Return `count` unused asset codes like AST-0001, AST-0002 (does not insert anything)."""
    taken = set(session.scalars(select(InvAsset.asset_code)).all())
    codes: list[str] = []
    number = 1
    while len(codes) < count:
        code = f'AST-{number:04d}'
        if code not in taken:
            codes.append(code)
        number += 1
    return codes
