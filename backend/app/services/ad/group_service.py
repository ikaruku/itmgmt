"""Active Directory group & membership operations."""

import re

from ldap3 import BASE, LEVEL, MODIFY_ADD, MODIFY_DELETE, MODIFY_REPLACE, SUBTREE
from ldap3.core.exceptions import LDAPException
from ldap3.utils.conv import escape_filter_chars
from ldap3.utils.dn import escape_rdn

from app.services.ad.dn import base_dn, norm_dn, parent_dn, require_scope
from app.services.ad.errors import ADError
from app.services.ad.ldap_client import (
    GROUP_ATTRS,
    MEMBER_ATTRS,
    attr_list,
    attr_value,
    connect,
    paged_search,
    to_group,
    to_member,
)

_BAD_SAM_RE = re.compile(r'["/\\\[\]:;|=,+*?<>]')


def _rdn_label(dn: str) -> str:
    rdn = re.split(r'(?<!\\),', dn, maxsplit=1)[0]
    return re.sub(r'^(?:CN|OU|DC)=', '', rdn, flags=re.IGNORECASE)


def _build_group_type(scope: str, group_type: str) -> int:
    scope_val = {'Global': 0x2, 'Domain Local': 0x4, 'Universal': 0x8}.get(scope)
    if not scope_val:
        raise ADError('Group scope must be Global, Domain Local, or Universal.')
    if group_type == 'Security':
        return (scope_val | 0x80000000) - 0x100000000
    if group_type == 'Distribution':
        return scope_val
    raise ADError('Group type must be Security or Distribution.')


def _get_group_entry(conn, cfg: dict, dn: str, attrs=None) -> dict:
    require_scope(dn, cfg)
    try:
        ok = conn.search(dn, '(objectClass=group)', search_scope=BASE, attributes=attrs or GROUP_ATTRS)
    except LDAPException:
        ok = False
    if not ok or not conn.response:
        raise ADError('Group not found in AD.')
    entry = next((e for e in conn.response if e.get('type') == 'searchResEntry'), None)
    if not entry:
        raise ADError('Group not found in AD.')
    return entry


def _read_member_dns(conn, group_dn: str, entry: dict) -> list[str]:
    attrs = entry['attributes']
    ranged_key = next((k for k in attrs if k.startswith('member;range=')), None)
    if not ranged_key:
        return [str(x) for x in attr_list(attrs.get('member')) if x]

    out = [str(x) for x in attr_list(attrs[ranged_key]) if x]
    key = ranged_key
    while not key.endswith('-*'):
        end = int(key.split('-')[-1])
        next_attr = f'member;range={end + 1}-*'
        conn.search(group_dn, '(objectClass=group)', search_scope=BASE, attributes=[next_attr])
        if not conn.response:
            break
        cur = conn.response[0]['attributes']
        key = next((k for k in cur if k.startswith('member;range=')), None)
        if not key:
            break
        out.extend(str(x) for x in attr_list(cur[key]) if x)
    return out


def _resolve_members(conn, cfg: dict, group_dn: str, member_dns: list[str]) -> list[dict]:
    if not member_dns:
        return []
    resolved: dict[str, dict] = {}
    search_bases = [base_dn(cfg)] if base_dn(cfg) else (cfg.get('managed_ous') or [])
    flt = f'(memberOf={escape_filter_chars(group_dn)})'
    for root in search_bases:
        if not root:
            continue
        try:
            for entry in paged_search(conn, root, flt, MEMBER_ATTRS, SUBTREE):
                if entry.get('type') == 'searchResEntry':
                    resolved[norm_dn(entry['dn'])] = to_member(entry)
        except LDAPException:
            pass

    members: list[dict] = []
    for member_dn in member_dns:
        key = norm_dn(member_dn)
        info = resolved.get(key)
        if not info:
            try:
                if conn.search(member_dn, '(objectClass=*)', search_scope=BASE, attributes=MEMBER_ATTRS) and conn.response:
                    entry = next((x for x in conn.response if x.get('type') == 'searchResEntry'), None)
                    if entry:
                        info = to_member(entry)
            except LDAPException:
                info = None
        if not info:
            label = _rdn_label(member_dn)
            info = {
                'dn': member_dn,
                'ou': parent_dn(member_dn),
                'name': label,
                'cn': label,
                'logon': '',
                'kind': 'other',
                'status': '',
                'email': '',
                'department': '',
                'description': '',
            }
        members.append(info)

    members.sort(
        key=lambda m: (
            0 if m['kind'] == 'user' else 1 if m['kind'] == 'group' else 2,
            (m['name'] or m['dn']).lower(),
        )
    )
    return members


def list_groups(cfg: dict, ou: str, sub: bool = False) -> list[dict]:
    require_scope(ou, cfg)
    conn = connect(cfg)
    try:
        scope = SUBTREE if sub else LEVEL
        res = paged_search(conn, ou, '(objectClass=group)', GROUP_ATTRS, scope)
        groups = [to_group(e) for e in res if e.get('type') == 'searchResEntry']
        return sorted(groups, key=lambda g: g['name'].lower())
    except LDAPException as exc:
        raise ADError(f'LDAP error: {exc}') from exc
    finally:
        conn.unbind()


def get_group(cfg: dict, dn: str) -> dict:
    conn = connect(cfg)
    try:
        entry = _get_group_entry(conn, cfg, dn)
        member_dns = _read_member_dns(conn, entry['dn'], entry)
        info = to_group(entry)
        info['member_count'] = len(member_dns)
        info['members'] = _resolve_members(conn, cfg, entry['dn'], member_dns)
        return info
    except LDAPException as exc:
        raise ADError(f'LDAP error: {exc}') from exc
    finally:
        conn.unbind()


def search_candidates(
    cfg: dict,
    q: str = '',
    kind: str = 'user',
    ou: str = '',
    limit: int = 200,
) -> list[dict]:
    ous = cfg.get('managed_ous') or []
    if not ous:
        raise ADError('Managed OUs are not configured in Domain Management > Settings.')

    target_ou = (ou or '').strip()
    if target_ou:
        require_scope(target_ou, cfg)
        search_roots = [target_ou]
    else:
        search_roots = ous

    if kind == 'user':
        base_flt = '(&(objectCategory=person)(objectClass=user))'
    elif kind == 'group':
        base_flt = '(objectClass=group)'
    else:
        base_flt = '(|(&(objectCategory=person)(objectClass=user))(objectClass=group))'

    term = (q or '').strip()
    if term:
        escaped = escape_filter_chars(term)
        flt = (
            f'(&{base_flt}(|(sAMAccountName=*{escaped}*)(displayName=*{escaped}*)'
            f'(cn=*{escaped}*)(description=*{escaped}*)(mail=*{escaped}*)))'
        )
    else:
        flt = base_flt

    conn = connect(cfg)
    try:
        seen: set[str] = set()
        out: list[dict] = []
        for root in search_roots:
            entries = (
                paged_search(conn, root, flt, MEMBER_ATTRS, SUBTREE)
                if target_ou
                else (conn.search(root, flt, search_scope=SUBTREE, attributes=MEMBER_ATTRS, size_limit=limit) and (conn.response or []))
            )
            for entry in entries or []:
                if entry.get('type') != 'searchResEntry':
                    continue
                key = norm_dn(entry['dn'])
                if key not in seen:
                    seen.add(key)
                    out.append(to_member(entry))
        low = term.lower()
        out.sort(
            key=lambda m: (
                0 if low and (m['logon'].lower() == low or m['name'].lower() == low) else 1,
                (m['name'] or m['logon']).lower(),
            )
        )
        return out[:limit]
    except LDAPException as exc:
        raise ADError(f'LDAP error: {exc}') from exc
    finally:
        conn.unbind()


def create_group(cfg: dict, payload: dict) -> dict:
    ou = (payload.get('ou') or '').strip()
    require_scope(ou, cfg)
    name = (payload.get('name') or '').strip()
    if not name or len(name) > 64:
        raise ADError('Group name (CN) must be 1-64 characters.')
    sam = (payload.get('sam') or name).strip()
    if not sam or len(sam) > 256 or _BAD_SAM_RE.search(sam):
        raise ADError('Group sAMAccountName is invalid.')
    gt = _build_group_type(payload.get('scope') or 'Global', payload.get('group_type') or 'Security')

    conn = connect(cfg)
    try:
        root_dn = base_dn(cfg)
        if root_dn:
            conn.search(root_dn, f'(sAMAccountName={escape_filter_chars(sam)})', attributes=['cn'])
            if any(e.get('type') == 'searchResEntry' for e in (conn.response or [])):
                raise ADError(f"Group name (sAMAccountName) '{sam}' already exists.")
        dn = f'CN={escape_rdn(name)},{ou}'
        attrs: dict = {'sAMAccountName': sam, 'groupType': gt}
        for key, ldap_attr in (('description', 'description'), ('email', 'mail')):
            val = (payload.get(key) or '').strip()
            if val:
                attrs[ldap_attr] = val
        conn.add(dn, ['top', 'group'], attrs)
        return {'dn': dn, 'name': name, 'sam': sam}
    except LDAPException as exc:
        raise ADError(f'LDAP error: {exc}') from exc
    finally:
        conn.unbind()


def _build_group_changes(conn, cfg: dict, dn: str, cur_sam: str, payload: dict) -> tuple[dict, str]:
    changes = {}
    for key, ldap_attr in (('description', 'description'), ('email', 'mail')):
        if key in payload:
            val = (payload[key] or '').strip()
            changes[ldap_attr] = [(MODIFY_REPLACE, [val] if val else [])]
    new_sam = (payload.get('sam') or '').strip()
    if new_sam and new_sam != cur_sam:
        if len(new_sam) > 256 or _BAD_SAM_RE.search(new_sam):
            raise ADError('Group sAMAccountName is invalid.')
        root_dn = base_dn(cfg)
        if root_dn:
            conn.search(root_dn, f'(sAMAccountName={escape_filter_chars(new_sam)})', attributes=['cn'])
            if any(
                e.get('type') == 'searchResEntry' and norm_dn(e['dn']) != norm_dn(dn)
                for e in (conn.response or [])
            ):
                raise ADError(f"Group name (sAMAccountName) '{new_sam}' already exists.")
        changes['sAMAccountName'] = [(MODIFY_REPLACE, [new_sam])]
    return changes, new_sam


def _rename_or_move_group(conn, cfg: dict, dn: str, cur_name: str, payload: dict) -> tuple[str, str]:
    new_name = (payload.get('name') or '').strip()
    target_ou = (payload.get('ou') or '').strip()
    rename = bool(new_name and new_name != cur_name)
    move = bool(target_ou and norm_dn(target_ou) != norm_dn(parent_dn(dn)))
    if rename and len(new_name) > 64:
        raise ADError('Group name (CN) must be 1-64 characters.')
    if move:
        require_scope(target_ou, cfg)
    if not (rename or move):
        return dn, cur_name

    rdn = f'CN={escape_rdn(new_name)}' if rename else re.split(r'(?<!\\),', dn, maxsplit=1)[0]
    conn.modify_dn(dn, rdn, new_superior=target_ou if move else None)
    return f'{rdn},{target_ou if move else parent_dn(dn)}', (new_name or cur_name)


def update_group(cfg: dict, dn: str, payload: dict) -> dict:
    conn = connect(cfg)
    try:
        entry = _get_group_entry(conn, cfg, dn)
        cur_name = attr_value(entry['attributes'].get('cn')) or ''
        cur_sam = attr_value(entry['attributes'].get('sAMAccountName')) or ''
        changes, new_sam = _build_group_changes(conn, cfg, dn, cur_sam, payload)
        if changes:
            conn.modify(dn, changes)
        new_dn, final_name = _rename_or_move_group(conn, cfg, dn, cur_name, payload)
        return {'dn': new_dn, 'name': final_name, 'sam': new_sam or cur_sam}
    except LDAPException as exc:
        raise ADError(f'LDAP error: {exc}') from exc
    finally:
        conn.unbind()


def update_members(cfg: dict, group_dn: str, add_dns: list[str], remove_dns: list[str]) -> dict:
    conn = connect(cfg)
    try:
        entry = _get_group_entry(conn, cfg, group_dn)
        grp_name = attr_value(entry['attributes'].get('cn')) or _rdn_label(group_dn)
        grp_sam = attr_value(entry['attributes'].get('sAMAccountName')) or grp_name
        existing = _read_member_dns(conn, entry['dn'], entry)
        existing_map = {norm_dn(d): d for d in existing}
        grp_norm = norm_dn(entry['dn'])

        to_add: list[str] = []
        seen_add: set[str] = set()
        for dn in add_dns:
            norm = norm_dn(dn)
            if not norm or norm == grp_norm or norm in existing_map or norm in seen_add:
                continue
            seen_add.add(norm)
            to_add.append(dn)

        to_remove: list[str] = []
        seen_rem: set[str] = set()
        for dn in remove_dns:
            norm = norm_dn(dn)
            if not norm or norm not in existing_map or norm in seen_rem:
                continue
            seen_rem.add(norm)
            to_remove.append(existing_map[norm])

        if to_add:
            conn.modify(entry['dn'], {'member': [(MODIFY_ADD, to_add)]})
        if to_remove:
            conn.modify(entry['dn'], {'member': [(MODIFY_DELETE, to_remove)]})

        return {
            'dn': entry['dn'],
            'name': grp_name,
            'sam': grp_sam,
            'added': len(to_add),
            'removed': len(to_remove),
            'added_labels': [_rdn_label(d) for d in to_add],
            'removed_labels': [_rdn_label(d) for d in to_remove],
        }
    except LDAPException as exc:
        raise ADError(f'LDAP error: {exc}') from exc
    finally:
        conn.unbind()
