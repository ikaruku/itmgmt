"""Pure IP helpers (no database access)."""

import re

IP_RE = re.compile(r'^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$')
PREFIX_RE = re.compile(r'^\d{1,3}\.\d{1,3}\.\d{1,3}$')
# Columns shared by the merged "usage" row of one IP address.
IP_KEYS = ('department', 'description', 'ip_type', 'ad_user', 'remark')


def parse_ip(ip: str | None) -> tuple[str, int] | None:
    """'10.37.16.5' -> ('10.37.16', 5). None if invalid or the host part is outside 1..254."""
    match = IP_RE.match(ip or '')
    if not match:
        return None
    octets = [int(x) for x in match.groups()]
    if any(x > 255 for x in octets) or not 1 <= octets[3] <= 254:
        return None
    return '.'.join(match.groups()[:3]), octets[3]


def prefix_key(prefix: str) -> tuple[int, ...]:
    """Sort key so 10.37.9 comes before 10.37.16."""
    return tuple(int(x) for x in prefix.split('.'))


def vlan_label(name: str | None) -> str:
    """'C VLAN 16' -> 'C'."""
    return re.sub(r'\s*VLAN\s*\d+\s*$', '', name or '', flags=re.I).strip() or (name or '')


def subnet_title(prefix: str, vlan_name: str) -> str:
    return f'{prefix}.0 - {vlan_label(vlan_name)}'


def merge_usage(records: list[dict]) -> dict:
    """Merge every usage source of one IP into one row. More than one source = duplicate (conflict)."""
    row = {key: (records[0].get(key) or '') for key in IP_KEYS}
    for rec in records[1:]:
        for key in IP_KEYS:
            row[key] = row[key] or (rec.get(key) or '')
    row['sources'] = [rec['source'] for rec in records]
    row['conflict'] = len(records) > 1
    row['entry_id'] = next((rec['ref'] for rec in records if rec['source'] == 'Manual'), None)
    if row['conflict']:
        note = 'DUPLICATE: ' + ', '.join(f"{rec['source']} {rec['ref']}" for rec in records)
        row['remark'] = f"{row['remark']} | {note}" if row['remark'] else note
    return row
