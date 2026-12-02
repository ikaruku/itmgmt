"""Active Directory user & OU operations."""

import re

from ldap3 import BASE, LEVEL, MODIFY_REPLACE, SUBTREE
from ldap3.core.exceptions import LDAPException
from ldap3.utils.conv import escape_filter_chars
from ldap3.utils.dn import escape_rdn

from app.services.ad.dn import base_dn, norm_dn, parent_dn, require_scope
from app.services.ad.errors import ADError
from app.services.ad.ldap_client import (
    UAC_DISABLED,
    UAC_NORMAL,
    USER_ATTRS,
    attr_value,
    connect,
    paged_search,
    to_user,
)

USER_ATTR_MAP = {
    'first': 'givenName',
    'last': 'sn',
    'display': 'displayName',
    'description': 'description',
    'office': 'physicalDeliveryOfficeName',
    'phone': 'telephoneNumber',
    'email': 'mail',
    'title': 'title',
    'department': 'department',
    'group_id': 'employeeID',
}


def list_ous(cfg: dict) -> list[dict]:
    conn = connect(cfg)
    try:
        out: dict[str, dict] = {}
        for root in cfg.get('managed_ous', []):
            res = paged_search(conn, root, '(objectClass=organizationalUnit)', ['name', 'description'])
            for entry in res:
                if entry.get('type') != 'searchResEntry':
                    continue
                dn = entry['dn']
                name = attr_value(entry['attributes'].get('name')) or dn
                is_root = norm_dn(dn) == norm_dn(root)
                out[norm_dn(dn)] = {
                    'dn': dn,
                    'name': name,
                    'parent': '' if is_root else parent_dn(dn),
                    'root': is_root,
                }
        return list(out.values())
    except LDAPException as exc:
        raise ADError(f'LDAP error: {exc}') from exc
    finally:
        conn.unbind()


def list_users(cfg: dict, ou: str, sub: bool = False) -> list[dict]:
    require_scope(ou, cfg)
    conn = connect(cfg)
    try:
        scope = SUBTREE if sub else LEVEL
        res = paged_search(conn, ou, '(&(objectCategory=person)(objectClass=user))', USER_ATTRS, scope)
        users = [to_user(e) for e in res if e.get('type') == 'searchResEntry']
        return sorted(users, key=lambda u: u['name'].lower())
    except LDAPException as exc:
        raise ADError(f'LDAP error: {exc}') from exc
    finally:
        conn.unbind()


def search_users(cfg: dict, q: str = '', limit: int = 30) -> list[dict]:
    ous = cfg.get('managed_ous') or []
    if not ous:
        raise ADError('Managed OUs are not configured in Domain Management > Settings.')
    term = (q or '').strip()
    if term:
        escaped = escape_filter_chars(term)
        flt = (
            '(&(objectCategory=person)(objectClass=user)'
            f'(|(sAMAccountName=*{escaped}*)(displayName=*{escaped}*)(cn=*{escaped}*)'
            f'(description=*{escaped}*)(mail=*{escaped}*)))'
        )
    else:
        flt = '(&(objectCategory=person)(objectClass=user))'

    conn = connect(cfg)
    try:
        seen: set[str] = set()
        out: list[dict] = []
        for root in ous:
            conn.search(root, flt, search_scope=SUBTREE, attributes=USER_ATTRS, size_limit=limit)
            for entry in conn.response or []:
                if entry.get('type') != 'searchResEntry':
                    continue
                key = norm_dn(entry['dn'])
                if key not in seen:
                    seen.add(key)
                    out.append(to_user(entry))
        low = term.lower()
        out.sort(key=lambda u: (0 if low and u['logon'].lower() == low else 1, u['name'].lower()))
        return out[:limit]
    except LDAPException as exc:
        raise ADError(f'LDAP error: {exc}') from exc
    finally:
        conn.unbind()


def _get_user(conn, cfg: dict, dn: str) -> dict:
    require_scope(dn, cfg)
    try:
        ok = conn.search(dn, '(&(objectCategory=person)(objectClass=user))', search_scope=BASE, attributes=USER_ATTRS)
    except LDAPException:
        ok = False
    if not ok or not conn.response:
        raise ADError('User not found in AD.')
    return to_user(conn.response[0])


def counts(cfg: dict, password_override: str | None = None) -> dict:
    conn = connect(cfg, password_override)
    try:
        ous = 0
        users = 0
        for root in cfg.get('managed_ous', []):
            ou_res = paged_search(conn, root, '(objectClass=organizationalUnit)', ['name'])
            usr_res = paged_search(conn, root, '(&(objectCategory=person)(objectClass=user))', ['cn'])
            ous += sum(1 for e in ou_res if e.get('type') == 'searchResEntry')
            users += sum(1 for e in usr_res if e.get('type') == 'searchResEntry')
        return {'ous': ous, 'users': users, 'server': str(conn.server)}
    except LDAPException as exc:
        raise ADError(f'LDAP error: {exc}') from exc
    finally:
        conn.unbind()


def _check_password(cfg: dict, password: str) -> None:
    min_len = int(cfg.get('password_min_length') or 8)
    if len(password or '') < min_len:
        raise ADError(f'Password must be at least {min_len} characters.')
    if cfg.get('security') == 'none':
        raise ADError('Setting or resetting passwords requires LDAPS or StartTLS in Domain Management > Settings.')


def _set_password(conn, dn: str, password: str, must_change: bool) -> None:
    if not conn.extend.microsoft.modify_password(dn, password):
        reason = conn.result.get('message') or conn.result.get('description')
        raise ADError(f'Password was rejected by AD (complexity/history policy?): {reason}')
    if must_change:
        conn.modify(dn, {'pwdLastSet': [(MODIFY_REPLACE, [0])]})


def create_user(cfg: dict, payload: dict) -> dict:
    ou = payload['ou']
    require_scope(ou, cfg)
    logon = (payload.get('logon') or '').strip()
    if not re.fullmatch(r'[A-Za-z0-9._\-]{1,20}', logon):
        raise ADError('Logon name must be 1-20 characters (letters, digits, dot, minus, underscore).')
    _check_password(cfg, payload['password'])

    display = (payload.get('display') or f"{payload.get('first', '')} {payload.get('last', '')}").strip() or logon
    conn = connect(cfg)
    try:
        root_dn = base_dn(cfg)
        if root_dn:
            conn.search(root_dn, f'(sAMAccountName={escape_filter_chars(logon)})', attributes=['cn'])
            if any(e.get('type') == 'searchResEntry' for e in (conn.response or [])):
                raise ADError(f"Logon name '{logon}' already exists.")

        dn = f'CN={escape_rdn(display)},{ou}'
        upn_suffix = cfg.get('upn_suffix') or ('@' + cfg.get('domain', ''))
        attrs: dict = {
            'sAMAccountName': logon,
            'userPrincipalName': f'{logon}{upn_suffix}',
            'userAccountControl': UAC_NORMAL | UAC_DISABLED,
        }
        for key, ldap_attr in USER_ATTR_MAP.items():
            val = (payload.get(key) or '').strip()
            if val:
                attrs[ldap_attr] = val
        attrs['displayName'] = display

        conn.add(dn, ['top', 'person', 'organizationalPerson', 'user'], attrs)
        try:
            _set_password(conn, dn, payload['password'], bool(payload.get('must_change')))
            if payload.get('enabled', True):
                conn.modify(dn, {'userAccountControl': [(MODIFY_REPLACE, [UAC_NORMAL])]})
        except Exception:
            conn.delete(dn)  # Avoid leaving half-created accounts behind
            raise
        return {'dn': dn, 'logon': logon}
    except LDAPException as exc:
        raise ADError(f'LDAP error: {exc}') from exc
    finally:
        conn.unbind()


def update_user(cfg: dict, dn: str, payload: dict) -> dict:
    conn = connect(cfg)
    try:
        _get_user(conn, cfg, dn)
        changes = {}
        for key, ldap_attr in USER_ATTR_MAP.items():
            if key in payload:
                val = (payload[key] or '').strip()
                changes[ldap_attr] = [(MODIFY_REPLACE, [val] if val else [])]
        if changes:
            conn.modify(dn, changes)

        new_dn = dn
        target_ou = (payload.get('ou') or '').strip()
        if target_ou and norm_dn(target_ou) != norm_dn(parent_dn(dn)):
            require_scope(target_ou, cfg)
            rdn = re.split(r'(?<!\\),', dn, maxsplit=1)[0]
            conn.modify_dn(dn, rdn, new_superior=target_ou)
            new_dn = f'{rdn},{target_ou}'
        return {'dn': new_dn}
    except LDAPException as exc:
        raise ADError(f'LDAP error: {exc}') from exc
    finally:
        conn.unbind()


def bulk_action(cfg: dict, dns: list[str], action: str) -> list[dict]:
    conn = connect(cfg)
    results: list[dict] = []
    service_sam = (cfg.get('bind_user') or '').split('@')[0].split('\\')[-1].lower()
    try:
        for dn in dns:
            try:
                user = _get_user(conn, cfg, dn)
                if action == 'unlock':
                    conn.modify(dn, {'lockoutTime': [(MODIFY_REPLACE, [0])]})
                else:
                    if user['logon'].lower() == service_sam:
                        raise ADError('The portal service account cannot be disabled or modified.')
                    conn.search(dn, '(objectClass=user)', search_scope=BASE, attributes=['userAccountControl'])
                    uac = int(attr_value(conn.response[0]['attributes']['userAccountControl']))
                    uac = (uac & ~UAC_DISABLED) if action == 'enable' else (uac | UAC_DISABLED)
                    conn.modify(dn, {'userAccountControl': [(MODIFY_REPLACE, [uac])]})
                results.append({'dn': dn, 'logon': user['logon'], 'ok': True})
            except (ADError, LDAPException) as exc:
                fallback_logon = dn.split(',')[0][3:] if dn.upper().startswith('CN=') else dn
                results.append({'dn': dn, 'logon': fallback_logon, 'ok': False, 'error': str(exc)})
        return results
    finally:
        conn.unbind()


def reset_password(cfg: dict, dn: str, password: str, must_change: bool, unlock: bool) -> dict:
    _check_password(cfg, password)
    conn = connect(cfg)
    try:
        user = _get_user(conn, cfg, dn)
        _set_password(conn, dn, password, must_change)
        if unlock:
            conn.modify(dn, {'lockoutTime': [(MODIFY_REPLACE, [0])]})
        return {'dn': dn, 'logon': user['logon']}
    except LDAPException as exc:
        raise ADError(f'LDAP error: {exc}') from exc
    finally:
        conn.unbind()


def browse_ous(cfg: dict, base: str) -> list[dict]:
    """List direct child OUs under `base` for the Managed OUs picker in Settings."""
    target_base = base or base_dn(cfg)
    if not target_base:
        raise ADError('Domain Name is not set.')
    conn = connect(cfg)
    try:
        res = paged_search(conn, target_base, '(objectClass=organizationalUnit)', ['name'], LEVEL)
        out = [
            {'dn': e['dn'], 'name': attr_value(e['attributes'].get('name')) or e['dn']}
            for e in res
            if e.get('type') == 'searchResEntry'
        ]
        return sorted(out, key=lambda x: x['name'].lower())
    except LDAPException as exc:
        raise ADError(f'LDAP error: {exc}') from exc
    finally:
        conn.unbind()
