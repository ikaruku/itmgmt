"""IP Usage: usage of IP addresses from the Asset List plus manual entries."""

from collections import defaultdict

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import InvAsset, InvIpEntry, InvModel, InvVlan
from app.schemas.inventory import IpBulkReserveIn, IpEntryIn
from app.services.audit_service import record_audit
from app.services.inventory.ip_utils import IP_KEYS, merge_usage, parse_ip, prefix_key, subnet_title

HOSTS_PER_SUBNET = 254


def collect_usage(session: Session) -> dict[str, list[dict]]:
    """ip -> list of usage records. Sources: `Asset` (Asset List IP) and `Manual` (IP entries)."""
    usage: dict[str, list[dict]] = defaultdict(list)
    assets = session.scalars(
        select(InvAsset)
        .where(InvAsset.ip_address.is_not(None))
        .options(
            joinedload(InvAsset.department),
            joinedload(InvAsset.model).joinedload(InvModel.category),
        )
    ).all()
    for asset in assets:
        if not parse_ip(asset.ip_address):
            continue
        category = asset.model.category.name if asset.model and asset.model.category else ''
        ip_type = 'Physical' if category.lower() in ('computer', 'mini pc') else category
        usage[asset.ip_address].append(
            {
                'source': 'Asset',
                'ref': asset.asset_code,
                'department': asset.department.name if asset.department else '',
                'description': asset.model.name if asset.model else '',
                'ip_type': ip_type,
                'ad_user': asset.ad_user,
                'remark': asset.area or '',
            }
        )
    for entry in session.scalars(select(InvIpEntry)).all():
        if parse_ip(entry.ip):
            usage[entry.ip].append(
                {
                    'source': 'Manual',
                    'ref': entry.id,
                    'department': entry.department,
                    'description': entry.description,
                    'ip_type': entry.ip_type,
                    'ad_user': entry.ad_user,
                    'remark': entry.remark,
                }
            )
    return usage


def all_subnets(session: Session, usage: dict[str, list[dict]]) -> list[dict]:
    """Subnets = VLANs that have a prefix, plus automatic subnets for used IPs without a VLAN."""
    subnets = {
        v.prefix: {'id': v.id, 'prefix': v.prefix, 'name': subnet_title(v.prefix, v.name), 'auto': False}
        for v in session.scalars(select(InvVlan).where(InvVlan.prefix.is_not(None))).all()
    }
    for ip in usage:
        prefix = parse_ip(ip)[0]  # type: ignore[index]
        if prefix not in subnets:
            subnets[prefix] = {'id': None, 'prefix': prefix, 'name': f'{prefix}.0 - Auto', 'auto': True}
    return [subnets[key] for key in sorted(subnets, key=prefix_key)]


def vlan_ip_stats(session: Session) -> dict[str, tuple[int, int]]:
    """prefix -> (IPs used by assets, IPs used by manual entries only)."""
    stats: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for ip, records in collect_usage(session).items():
        prefix = parse_ip(ip)[0]  # type: ignore[index]
        stats[prefix][0 if any(r['source'] != 'Manual' for r in records) else 1] += 1
    return {k: (v[0], v[1]) for k, v in stats.items()}


def ip_overview(session: Session) -> dict:
    usage = collect_usage(session)
    subnets = all_subnets(session, usage)
    stat = {s['prefix']: {'used': 0, 'conflicts': 0, 'assets': 0, 'manual': 0} for s in subnets}
    for ip, records in usage.items():
        st = stat[parse_ip(ip)[0]]  # type: ignore[index]
        st['used'] += 1
        st['conflicts'] += len(records) > 1
        if any(r['source'] != 'Manual' for r in records):
            st['assets'] += 1
        else:
            st['manual'] += 1
    out = [
        {**s, **stat[s['prefix']], 'total': HOSTS_PER_SUBNET, 'free': HOSTS_PER_SUBNET - stat[s['prefix']]['used']}
        for s in subnets
    ]
    return {
        'subnets': out,
        'used': sum(x['used'] for x in out),
        'total': HOSTS_PER_SUBNET * len(out),
        'conflicts': sum(x['conflicts'] for x in out),
    }


def subnet_detail(session: Session, prefix: str) -> list[dict]:
    """All 254 host addresses of a subnet, with usage when present."""
    usage = collect_usage(session)
    rows = []
    for host in range(1, HOSTS_PER_SUBNET + 1):
        ip = f'{prefix}.{host}'
        if ip in usage:
            rows.append({'ip': ip, 'used': True, **merge_usage(usage[ip])})
        else:
            rows.append(
                {'ip': ip, 'used': False, 'sources': [], 'conflict': False, 'entry_id': None, **{k: '' for k in IP_KEYS}}
            )
    return rows


# ---------- manual IP entries ----------


def entry_dict(entry: InvIpEntry) -> dict:
    return {'id': entry.id, 'ip': entry.ip, **{k: getattr(entry, k) or '' for k in IP_KEYS}}


def get_entry_or_404(session: Session, entry_id: int) -> InvIpEntry:
    entry = session.get(InvIpEntry, entry_id)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='IP entry not found.')
    return entry


def _clean_entry(session: Session, payload: IpEntryIn, exclude_id: int | None = None) -> dict:
    ip = payload.ip.strip()
    if not parse_ip(ip):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Invalid IP (must be a.b.c.d with last octet 1-254).',
        )
    clash = session.scalar(select(InvIpEntry).where(InvIpEntry.ip == ip, InvIpEntry.id != (exclude_id or 0)))
    if clash:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f'IP {ip} already exists in manual entries.')
    data = {'ip': ip}
    for key in IP_KEYS:
        data[key] = (getattr(payload, key) or '').strip() or None
    return data


def create_entry(session: Session, actor_id: int, payload: IpEntryIn) -> InvIpEntry:
    entry = InvIpEntry(**_clean_entry(session, payload))
    session.add(entry)
    session.flush()
    record_audit(session, actor_id, 'inventory.ip_entry.created', entry.ip, {'id': entry.id})
    session.commit()
    return entry


def bulk_create_entries(session: Session, actor_id: int, payload: IpBulkReserveIn) -> dict:
    """Reserve a contiguous IPv4 range within a single /24 subnet."""
    start_str = payload.start_ip.strip()
    end_str = (payload.end_ip or '').strip() or start_str
    start_parsed = parse_ip(start_str)
    end_parsed = parse_ip(end_str)
    if not start_parsed or not end_parsed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Start IP and End IP must be valid a.b.c.d addresses with host octets 1-254.',
        )
    start_prefix, start_host = start_parsed
    end_prefix, end_host = end_parsed
    if start_prefix != end_prefix:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Start IP and End IP must be in the same /24 subnet.',
        )
    if end_host < start_host:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='End IP cannot be lower than Start IP.',
        )

    targets = [f'{start_prefix}.{host}' for host in range(start_host, end_host + 1)]
    used_manual = set(session.scalars(select(InvIpEntry.ip).where(InvIpEntry.ip.in_(targets))).all())
    used_assets = set(session.scalars(select(InvAsset.ip_address).where(InvAsset.ip_address.in_(targets))).all())
    occupied = used_manual | used_assets

    if occupied and not payload.skip_existing:
        sample = sorted(occupied, key=lambda ip: int(ip.split('.')[-1]))[0]
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f'{len(occupied)} IP(s) already in use (e.g. {sample}). Enable "Skip already used IPs" or adjust the range.',
        )

    to_create = [ip for ip in targets if ip not in occupied]
    if not to_create:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='All IP addresses in the selected range are already in use.',
        )

    meta = {key: (getattr(payload, key) or '').strip() or None for key in IP_KEYS}
    for ip in to_create:
        session.add(InvIpEntry(ip=ip, **meta))
    session.flush()
    record_audit(
        session,
        actor_id,
        'inventory.ip_entry.bulk_created',
        f'{start_str}..{end_str}',
        {'created': len(to_create), 'skipped': len(targets) - len(to_create)},
    )
    session.commit()
    return {'created': len(to_create), 'skipped': len(targets) - len(to_create), 'ips': to_create}


def update_entry(session: Session, actor_id: int, entry_id: int, payload: IpEntryIn) -> InvIpEntry:
    entry = get_entry_or_404(session, entry_id)
    for key, value in _clean_entry(session, payload, entry_id).items():
        setattr(entry, key, value)
    record_audit(session, actor_id, 'inventory.ip_entry.updated', entry.ip, {'id': entry.id})
    session.commit()
    return entry


def delete_entry(session: Session, actor_id: int, entry_id: int) -> str:
    entry = get_entry_or_404(session, entry_id)
    ip = entry.ip
    session.delete(entry)
    record_audit(session, actor_id, 'inventory.ip_entry.deleted', ip, {'id': entry_id})
    session.commit()
    return ip
