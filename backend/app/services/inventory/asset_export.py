"""Excel export for Asset List (follows active filters and includes dynamic category columns)."""

from collections import Counter
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import InvCategory
from app.services.export_service import build_xlsx

BASE_HEADERS = ['Code', 'Area', 'Department', 'VLAN', 'Model', 'Category', 'User', 'AD User', 'IP Address']


def _base_row(asset: dict) -> list[object]:
    return [
        asset['asset_code'],
        asset['area'],
        asset['department'],
        asset['vlan'],
        asset['model'],
        asset['category'],
        asset['user_name'],
        asset['ad_user'],
        asset['ip_address'],
    ]


def _field_header(field) -> str:
    return f'{field.label} ({field.unit})' if field.unit else field.label


def _specs_summary(asset: dict, fields: list) -> str:
    attrs = asset.get('attributes') or {}
    parts: list[str] = []
    for f in fields:
        val = attrs.get(f.key)
        if val is None or val == '':
            continue
        formatted = f'{val} {f.unit}' if f.unit else str(val)
        parts.append(f'{f.label}: {formatted}')
    return '; '.join(parts)


def _unique_sheet_name(raw: str, taken: set[str]) -> str:
    base = (raw or 'Category').strip()[:31] or 'Category'
    name = base
    n = 2
    while name.lower() in taken:
        suffix = f' ({n})'
        name = f'{base[: 31 - len(suffix)]}{suffix}'
        n += 1
    taken.add(name.lower())
    return name


def export_assets_xlsx(
    session: Session,
    assets: list[dict],
    category_id: int | None = None,
    exported_by: str = '',
) -> bytes:
    """Build an .xlsx workbook for filtered assets.

    - When filtered by a single category, sheet 1 includes that category's dynamic columns directly.
    - When exporting all categories, sheet 1 has a compact `Specs` column and each category with
      assets gets its own sheet with full dynamic columns.
    """
    categories = session.scalars(
        select(InvCategory).options(selectinload(InvCategory.fields)).order_by(InvCategory.name)
    ).all()
    fields_by_cat: dict[int, list] = {
        c.id: [f for f in c.fields if f.is_active] for c in categories
    }
    cat_by_id = {c.id: c for c in categories}

    sheets: list[tuple[str, list[str], list[list[object]]]] = []
    taken_names = {'asset list', 'summary'}

    if category_id and category_id in cat_by_id:
        cat_fields = fields_by_cat.get(category_id, [])
        headers = [*BASE_HEADERS, *(_field_header(f) for f in cat_fields)]
        rows = [
            [*_base_row(a), *((a.get('attributes') or {}).get(f.key, '') for f in cat_fields)]
            for a in assets
        ]
        sheets.append(('Asset List', headers, rows))
    else:
        headers = [*BASE_HEADERS, 'Specs']
        rows = [
            [*_base_row(a), _specs_summary(a, fields_by_cat.get(a.get('category_id') or 0, []))]
            for a in assets
        ]
        sheets.append(('Asset List', headers, rows))

        # Per-category sheets so each category's dynamic columns can be filtered/sorted cleanly in Excel.
        grouped: dict[int, list[dict]] = {}
        for a in assets:
            cid = a.get('category_id')
            if cid and fields_by_cat.get(cid):
                grouped.setdefault(cid, []).append(a)
        for cid, cat_assets in grouped.items():
            cat = cat_by_id.get(cid)
            if not cat:
                continue
            cat_fields = fields_by_cat[cid]
            sheet_name = _unique_sheet_name(cat.name, taken_names)
            cat_headers = [*BASE_HEADERS, *(_field_header(f) for f in cat_fields)]
            cat_rows = [
                [*_base_row(a), *((a.get('attributes') or {}).get(f.key, '') for f in cat_fields)]
                for a in cat_assets
            ]
            sheets.append((sheet_name, cat_headers, cat_rows))

    # Summary sheet
    by_cat = Counter(a['category'] or 'Uncategorized' for a in assets)
    by_dept = Counter(a['department'] or 'Unassigned' for a in assets)
    summary_rows: list[list[object]] = [
        ['Exported At (UTC)', datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')],
        ['Exported By', exported_by or 'System'],
        ['Total Assets', len(assets)],
        ['', ''],
        ['By Category', 'Count'],
        *([name, count] for name, count in sorted(by_cat.items())),
        ['', ''],
        ['By Department', 'Count'],
        *([name, count] for name, count in sorted(by_dept.items())),
    ]
    sheets.append(('Summary', ['Metric', 'Value'], summary_rows))

    return build_xlsx(sheets)
