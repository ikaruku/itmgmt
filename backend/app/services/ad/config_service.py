"""Active Directory configuration service backed strictly by `backend/.env`.

All AD connection settings, Managed OUs, user defaults, and `AD_BIND_PASSWORD`
are stored exclusively in `backend/.env` (never in PostgreSQL).
"""

from dotenv import dotenv_values
from sqlalchemy.orm import Session

from app.core import config as app_config
from app.core.config import settings
from app.services.ad.dn import base_dn, norm_dn_display
from app.services.ad.errors import ADError
from app.services.audit_service import record_audit


def _parse_bool(raw, default: bool) -> bool:
    if raw is None or raw == '':
        return default
    if isinstance(raw, bool):
        return raw
    return str(raw).strip().lower() in ('1', 'true', 'yes', 'on')


def _parse_int(raw, default: int) -> int:
    try:
        return int(raw) if raw not in (None, '') else default
    except (TypeError, ValueError):
        return default


def _split_ous(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [norm_dn_display(item) for item in raw.split(';') if item.strip()]


def _read_env_map() -> dict[str, str | None]:
    if app_config.ENV_FILE.is_file():
        return dotenv_values(app_config.ENV_FILE)
    return {}


def build_defaults() -> dict:
    managed_ous = _split_ous(settings.ad_managed_ous)
    return {
        'dc_host': settings.ad_dc_host,
        'dc_backup': settings.ad_dc_backup,
        'port': settings.ad_port,
        'security': settings.ad_security,
        'verify_cert': settings.ad_verify_cert,
        'ca_cert': settings.ad_ca_cert,
        'timeout': settings.ad_timeout,
        'domain': settings.ad_domain,
        'netbios': settings.ad_netbios,
        'managed_ous': managed_ous,
        'bind_user': settings.ad_bind_user,
        'upn_suffix': settings.ad_upn_suffix,
        'default_ou': settings.ad_default_ou or (managed_ous[0] if managed_ous else ''),
        'logon_format': settings.ad_logon_format or '{first}.{last}',
        'password_min_length': settings.ad_password_min_length,
        'must_change': settings.ad_must_change,
        'enable_new': settings.ad_enable_new,
    }


def get_bind_password(override: str | None = None) -> str:
    """Return optional transient test password or the `.env` bind password."""
    if override:
        return override
    env = _read_env_map()
    if 'AD_BIND_PASSWORD' in env and env['AD_BIND_PASSWORD'] is not None:
        return env['AD_BIND_PASSWORD']
    return settings.ad_bind_password


def load_config(_session: Session | None = None) -> dict:
    """Load all AD settings from `backend/.env` (falling back to in-memory `settings`)."""
    cfg = build_defaults()
    env = _read_env_map()
    if not env:
        return cfg

    str_keys = {
        'AD_DC_HOST': 'dc_host',
        'AD_DC_BACKUP': 'dc_backup',
        'AD_SECURITY': 'security',
        'AD_CA_CERT': 'ca_cert',
        'AD_DOMAIN': 'domain',
        'AD_NETBIOS': 'netbios',
        'AD_BIND_USER': 'bind_user',
        'AD_UPN_SUFFIX': 'upn_suffix',
        'AD_DEFAULT_OU': 'default_ou',
        'AD_LOGON_FORMAT': 'logon_format',
    }
    for env_key, field in str_keys.items():
        if env_key in env and env[env_key] is not None:
            cfg[field] = env[env_key]

    if 'AD_PORT' in env:
        cfg['port'] = _parse_int(env['AD_PORT'], cfg['port'])
    if 'AD_TIMEOUT' in env:
        cfg['timeout'] = _parse_int(env['AD_TIMEOUT'], cfg['timeout'])
    if 'AD_PASSWORD_MIN_LENGTH' in env:
        cfg['password_min_length'] = _parse_int(env['AD_PASSWORD_MIN_LENGTH'], cfg['password_min_length'])

    if 'AD_VERIFY_CERT' in env:
        cfg['verify_cert'] = _parse_bool(env['AD_VERIFY_CERT'], cfg['verify_cert'])
    if 'AD_MUST_CHANGE' in env:
        cfg['must_change'] = _parse_bool(env['AD_MUST_CHANGE'], cfg['must_change'])
    if 'AD_ENABLE_NEW' in env:
        cfg['enable_new'] = _parse_bool(env['AD_ENABLE_NEW'], cfg['enable_new'])

    if 'AD_MANAGED_OUS' in env and env['AD_MANAGED_OUS'] is not None:
        cfg['managed_ous'] = _split_ous(env['AD_MANAGED_OUS'])
    if not cfg['default_ou'] and cfg['managed_ous']:
        cfg['default_ou'] = cfg['managed_ous'][0]
    if not cfg['logon_format']:
        cfg['logon_format'] = '{first}.{last}'

    return cfg


def save_config(
    session: Session,
    actor_id: int,
    data: dict,
    bind_password: str | None = None,
) -> dict:
    """Persist all AD settings into `backend/.env` and refresh in-memory `settings`."""
    defaults = build_defaults()
    clean = {key: data.get(key, defaults[key]) for key in defaults}
    clean['managed_ous'] = [norm_dn_display(x) for x in clean['managed_ous'] if str(x).strip()]

    if bind_password and ('\n' in bind_password or '\r' in bind_password):
        raise ADError('Service account password cannot contain newlines.')

    managed_ous_str = ';'.join(clean['managed_ous'])
    env_updates = {
        'AD_DC_HOST': str(clean['dc_host'] or ''),
        'AD_DC_BACKUP': str(clean['dc_backup'] or ''),
        'AD_PORT': str(int(clean['port'])),
        'AD_SECURITY': str(clean['security'] or 'ldaps'),
        'AD_VERIFY_CERT': 'true' if clean['verify_cert'] else 'false',
        'AD_CA_CERT': str(clean['ca_cert'] or ''),
        'AD_TIMEOUT': str(int(clean['timeout'])),
        'AD_DOMAIN': str(clean['domain'] or ''),
        'AD_NETBIOS': str(clean['netbios'] or ''),
        'AD_MANAGED_OUS': managed_ous_str,
        'AD_BIND_USER': str(clean['bind_user'] or ''),
        'AD_UPN_SUFFIX': str(clean['upn_suffix'] or ''),
        'AD_DEFAULT_OU': str(clean['default_ou'] or ''),
        'AD_LOGON_FORMAT': str(clean['logon_format'] or '{first}.{last}'),
        'AD_PASSWORD_MIN_LENGTH': str(int(clean['password_min_length'])),
        'AD_MUST_CHANGE': 'true' if clean['must_change'] else 'false',
        'AD_ENABLE_NEW': 'true' if clean['enable_new'] else 'false',
    }

    password_updated = False
    if bind_password:
        env_updates['AD_BIND_PASSWORD'] = bind_password
        password_updated = True

    app_config.update_env_vars(env_updates)

    # Sync in-memory settings immediately so no server restart is needed
    settings.ad_dc_host = env_updates['AD_DC_HOST']
    settings.ad_dc_backup = env_updates['AD_DC_BACKUP']
    settings.ad_port = int(clean['port'])
    settings.ad_security = env_updates['AD_SECURITY']
    settings.ad_verify_cert = bool(clean['verify_cert'])
    settings.ad_ca_cert = env_updates['AD_CA_CERT']
    settings.ad_timeout = int(clean['timeout'])
    settings.ad_domain = env_updates['AD_DOMAIN']
    settings.ad_netbios = env_updates['AD_NETBIOS']
    settings.ad_managed_ous = managed_ous_str
    settings.ad_bind_user = env_updates['AD_BIND_USER']
    settings.ad_upn_suffix = env_updates['AD_UPN_SUFFIX']
    settings.ad_default_ou = env_updates['AD_DEFAULT_OU']
    settings.ad_logon_format = env_updates['AD_LOGON_FORMAT']
    settings.ad_password_min_length = int(clean['password_min_length'])
    settings.ad_must_change = bool(clean['must_change'])
    settings.ad_enable_new = bool(clean['enable_new'])
    if password_updated:
        settings.ad_bind_password = bind_password

    record_audit(
        session,
        actor_user_id=actor_id,
        action='ad.config.updated',
        target=clean.get('dc_host') or 'ad_config',
        detail={
            'domain': clean.get('domain'),
            'managed_ous': clean['managed_ous'],
            'password_updated': password_updated,
        },
    )
    session.commit()
    return load_config()


def public_config(cfg: dict) -> dict:
    defaults = build_defaults()
    out = {key: cfg.get(key, defaults[key]) for key in defaults}
    out['password_set'] = bool(get_bind_password())
    out['base_dn'] = base_dn(cfg)
    return out


def status_summary(cfg: dict) -> dict:
    configured = bool(
        cfg.get('dc_host')
        and cfg.get('bind_user')
        and get_bind_password()
        and cfg.get('managed_ous')
    )
    return {
        'configured': configured,
        'dc_host': cfg.get('dc_host', ''),
        'default_ou': cfg.get('default_ou', ''),
        'upn_suffix': cfg.get('upn_suffix', ''),
        'logon_format': cfg.get('logon_format', '{first}.{last}'),
        'password_min_length': int(cfg.get('password_min_length') or 8),
        'must_change': bool(cfg.get('must_change', True)),
        'enable_new': bool(cfg.get('enable_new', True)),
        'domain': cfg.get('domain', ''),
    }
