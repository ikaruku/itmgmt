"""Distinguished Name (DN) helpers and Managed OUs scope enforcement."""

import re

from app.services.ad.errors import ADError


def norm_dn_display(dn: str) -> str:
    return re.sub(r'\s*(?<!\\),\s*', ',', dn.strip())


def norm_dn(dn: str) -> str:
    return norm_dn_display(dn).lower()


def base_dn(cfg: dict) -> str:
    domain = (cfg.get('domain') or '').strip()
    return ','.join(f'DC={part}' for part in domain.split('.') if part)


def parent_dn(dn: str) -> str:
    parts = re.split(r'(?<!\\),', dn, maxsplit=1)
    return parts[1] if len(parts) > 1 else ''


def in_scope(dn: str, cfg: dict) -> bool:
    target = norm_dn(dn)
    return any(
        target == norm_dn(ou) or target.endswith(',' + norm_dn(ou))
        for ou in cfg.get('managed_ous', [])
    )


def require_scope(dn: str, cfg: dict) -> None:
    if not in_scope(dn, cfg):
        raise ADError('Target is outside the Managed OUs configured in Domain Management > Settings.')
