"""Excel export for IP Usage: one sheet per /24 subnet (.1 - .254) plus a Summary sheet."""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.services.export_service import build_xlsx
from app.services.inventory.ip_service import HOSTS_PER_SUBNET, all_subnets, collect_usage
from app.services.inventory.ip_utils import merge_usage

SUBNET_HEADERS = ['IP Address', 'Department', 'Description', 'Type', 'AD User', 'Remark', 'Source']


def _unique_sheet_name(raw: str, taken: set[str]) -> str:
    base = (raw or 'Subnet').strip()[:31] or 'Subnet'
    name = base
    n = 2
    while name.lower() in taken:
        suffix = f' ({n})'
        name = f'{base[: 31 - len(suffix)]}{suffix}'
        n += 1
    taken.add(name.lower())
    return name


def export_ip_xlsx(session: Session, prefix: str | None = None) -> bytes:
    """Export all subnets (with Summary) or a single subnet when `prefix` is provided."""
    usage = collect_usage(session)
    subnets = all_subnets(session, usage)
    if prefix:
        subnets = [s for s in subnets if s['prefix'] == prefix]
        if not subnets:
            subnets = [{'prefix': prefix, 'name': f'{prefix}.0 - Auto'}]
    elif not subnets:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail='No subnets to export yet. Add a VLAN prefix in Master Data or assign an IP first.',
        )

    sheets: list[tuple[str, list[str], list[list[object]]]] = []
    taken_names: set[str] = {'summary'} if not prefix else set()
    summary_rows: list[list[object]] = []

    for sub in subnets:
        sub_prefix = sub['prefix']
        sheet_name = _unique_sheet_name(sub['name'], taken_names)
        rows: list[list[object]] = []
        used_count = asset_count = manual_count = conflict_count = 0

        for host in range(1, HOSTS_PER_SUBNET + 1):
            ip = f'{sub_prefix}.{host}'
            if ip in usage:
                recs = usage[ip]
                merged = merge_usage(recs)
                rows.append(
                    [
                        ip,
                        merged['department'],
                        merged['description'],
                        merged['ip_type'],
                        merged['ad_user'],
                        merged['remark'],
                        ', '.join(merged['sources']),
                    ]
                )
                used_count += 1
                conflict_count += 1 if merged['conflict'] else 0
                if any(r['source'] != 'Manual' for r in recs):
                    asset_count += 1
                else:
                    manual_count += 1
            else:
                rows.append([ip, '', '', '', '', '', 'Free'])

        sheets.append((sheet_name, SUBNET_HEADERS, rows))
        pct = f'{round(used_count / HOSTS_PER_SUBNET * 100)}%'
        summary_rows.append(
            [
                sub['name'],
                f'{sub_prefix}.0/24',
                HOSTS_PER_SUBNET,
                used_count,
                asset_count,
                manual_count,
                HOSTS_PER_SUBNET - used_count,
                pct,
                conflict_count,
            ]
        )

    if not prefix:
        tot_used = sum(r[3] for r in summary_rows)
        tot_total = HOSTS_PER_SUBNET * len(summary_rows)
        summary_rows.append(
            [
                'TOTAL',
                '',
                tot_total,
                tot_used,
                sum(r[4] for r in summary_rows),
                sum(r[5] for r in summary_rows),
                tot_total - tot_used,
                f'{round(tot_used / tot_total * 100)}%' if tot_total else '0%',
                sum(r[8] for r in summary_rows),
            ]
        )
        sheets.append(
            (
                'Summary',
                ['Subnet', 'Prefix', 'Total IP', 'Used', 'Asset IP', 'Manual IP', 'Free IP', 'Usage', 'Duplicates'],
                summary_rows,
            )
        )

    return build_xlsx(sheets)
