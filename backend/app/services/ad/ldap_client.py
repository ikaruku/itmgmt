"""LDAP connection helper and Active Directory attribute mappers."""

from datetime import datetime
import re
import ssl

from ldap3 import FIRST, NONE, SUBTREE, Connection, Server, ServerPool, Tls
from ldap3.core.exceptions import LDAPException

from app.services.ad.config_service import get_bind_password
from app.services.ad.dn import parent_dn
from app.services.ad.errors import ADError

UAC_DISABLED = 0x2
UAC_NORMAL = 0x200
UAC_LOCKED = 0x10
UAC_PWD_EXPIRED = 0x800000

USER_ATTRS = [
    'cn',
    'sAMAccountName',
    'userPrincipalName',
    'givenName',
    'sn',
    'displayName',
    'description',
    'physicalDeliveryOfficeName',
    'telephoneNumber',
    'mail',
    'title',
    'department',
    'employeeID',
    'userAccountControl',
    'msDS-User-Account-Control-Computed',
    'lockoutTime',
    'lastLogonTimestamp',
    'pwdLastSet',
    'whenCreated',
    'memberOf',
    'distinguishedName',
]

GROUP_ATTRS = [
    'cn',
    'sAMAccountName',
    'description',
    'mail',
    'groupType',
    'member',
    'whenCreated',
    'distinguishedName',
]

MEMBER_ATTRS = [
    'cn',
    'sAMAccountName',
    'displayName',
    'mail',
    'department',
    'description',
    'objectClass',
    'userAccountControl',
    'msDS-User-Account-Control-Computed',
    'lockoutTime',
    'distinguishedName',
]


def connect(cfg: dict, password_override: str | None = None) -> Connection:
    """Open and bind an LDAP connection to the configured Domain Controller."""
    if not cfg.get('dc_host'):
        raise ADError('Domain Controller is not configured. Open Domain Management > Settings first.')
    if not cfg.get('bind_user'):
        raise ADError('Service account username is not configured.')

    pw = get_bind_password(password_override)
    if not pw:
        raise ADError('Service account password is not configured. Set AD_BIND_PASSWORD in backend/.env.')

    use_ssl = cfg['security'] == 'ldaps'
    tls = None
    if cfg['security'] in ('ldaps', 'starttls'):
        verify = bool(cfg.get('verify_cert'))
        tls = Tls(
            validate=ssl.CERT_REQUIRED if verify else ssl.CERT_NONE,
            ca_certs_data=cfg.get('ca_cert') or None,
        )

    hosts = [h.strip() for h in (cfg['dc_host'], cfg.get('dc_backup', '')) if h and h.strip()]
    servers = [
        Server(
            host,
            port=int(cfg['port']),
            use_ssl=use_ssl,
            tls=tls,
            get_info=NONE,
            connect_timeout=int(cfg['timeout']),
        )
        for host in hosts
    ]
    target = servers[0] if len(servers) == 1 else ServerPool(servers, FIRST, active=True, exhaust=True)
    try:
        conn = Connection(
            target,
            user=cfg['bind_user'],
            password=pw,
            auto_bind=False,
            raise_exceptions=True,
            receive_timeout=int(cfg['timeout']) * 3,
        )
        conn.open()
        if cfg['security'] == 'starttls':
            conn.start_tls()
        conn.bind()
        return conn
    except LDAPException as exc:
        raise ADError(f'Cannot connect/bind to AD: {exc}') from exc


def attr_value(value):
    if isinstance(value, list):
        value = value[0] if value else None
    if isinstance(value, datetime):
        return None if value.year <= 1601 else value.strftime('%Y-%m-%d %H:%M')
    if isinstance(value, bytes):
        return value.decode(errors='ignore')
    return value


def attr_list(value) -> list:
    if value is None:
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


def user_status(attrs: dict) -> str:
    uac = int(attr_value(attrs.get('userAccountControl')) or 0)
    computed = attr_value(attrs.get('msDS-User-Account-Control-Computed'))
    lock_time = attrs.get('lockoutTime')
    locked = bool(int(computed) & UAC_LOCKED) if computed not in (None, '') else bool(attr_value(lock_time))
    expired = bool(int(computed) & UAC_PWD_EXPIRED) if computed not in (None, '') else False
    disabled = bool(uac & UAC_DISABLED)
    if disabled:
        return 'Disabled'
    if locked:
        return 'Locked'
    if expired:
        return 'Password Expired'
    return 'Active'


def group_meta(group_type) -> tuple[str, str]:
    gt = int(group_type or 0)
    kind = 'Security' if (gt & 0x80000000) else 'Distribution'
    if gt & 0x8:
        scope = 'Universal'
    elif gt & 0x4:
        scope = 'Domain Local'
    elif gt & 0x2:
        scope = 'Global'
    elif gt & 0x1:
        scope = 'Builtin'
    else:
        scope = ''
    return scope, kind


def to_user(entry: dict) -> dict:
    attrs = entry['attributes']

    def s(key: str) -> str:
        return attr_value(attrs.get(key)) or ''

    groups = attrs.get('memberOf') or []
    group_list = groups if isinstance(groups, list) else [groups]
    return {
        'dn': entry['dn'],
        'ou': parent_dn(entry['dn']),
        'name': s('cn'),
        'logon': s('sAMAccountName'),
        'upn': s('userPrincipalName'),
        'first': s('givenName'),
        'last': s('sn'),
        'display': s('displayName'),
        'description': s('description'),
        'office': s('physicalDeliveryOfficeName'),
        'phone': s('telephoneNumber'),
        'email': s('mail'),
        'title': s('title'),
        'department': s('department'),
        'group_id': s('employeeID'),
        'status': user_status(attrs),
        'last_logon': s('lastLogonTimestamp'),
        'pwd_last_set': s('pwdLastSet'),
        'created': s('whenCreated'),
        'groups': [re.split(r'(?<!\\),', g)[0].replace('CN=', '') for g in group_list],
    }


def to_group(entry: dict) -> dict:
    attrs = entry['attributes']

    def s(key: str) -> str:
        return attr_value(attrs.get(key)) or ''

    scope, group_type = group_meta(attr_value(attrs.get('groupType')))
    raw_members = next((v for k, v in attrs.items() if k == 'member' or k.startswith('member;range=')), None)
    return {
        'dn': entry['dn'],
        'ou': parent_dn(entry['dn']),
        'name': s('cn'),
        'sam': s('sAMAccountName'),
        'description': s('description'),
        'email': s('mail'),
        'scope': scope,
        'group_type': group_type,
        'member_count': len(attr_list(raw_members)),
        'created': s('whenCreated'),
    }


def to_member(entry: dict) -> dict:
    attrs = entry['attributes']

    def s(key: str) -> str:
        return attr_value(attrs.get(key)) or ''

    classes = {str(c).lower() for c in attr_list(attrs.get('objectClass'))}
    if 'group' in classes:
        kind, status = 'group', 'Group'
    elif 'computer' in classes:
        kind, status = 'computer', 'Computer'
    elif 'user' in classes:
        kind, status = 'user', user_status(attrs)
    else:
        kind, status = 'other', ''

    return {
        'dn': entry['dn'],
        'ou': parent_dn(entry['dn']),
        'name': s('displayName') or s('cn'),
        'cn': s('cn'),
        'logon': s('sAMAccountName'),
        'kind': kind,
        'status': status,
        'email': s('mail'),
        'department': s('department'),
        'description': s('description'),
    }


def paged_search(conn: Connection, base: str, flt: str, attrs: list[str], scope=SUBTREE):
    return conn.extend.standard.paged_search(
        base,
        flt,
        search_scope=scope,
        attributes=attrs,
        paged_size=500,
        generator=False,
    )
