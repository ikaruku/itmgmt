"""Active Directory / Domain Management routes (`/api/ad/*`)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import require_permission, require_superadmin
from app.db.session import get_session
from app.models import User
from app.realtime.events import emit_event
from app.schemas.ad import (
    AdConfigIn,
    AdDnList,
    AdGroupCreate,
    AdGroupMembersUpdate,
    AdGroupUpdate,
    AdResetPassword,
    AdTestIn,
    AdUserCreate,
    AdUserUpdate,
)
from app.services.ad import ADError, config_service, dn as ad_dn, group_service, user_service
from app.services.audit_service import record_audit

router = APIRouter(prefix='/api/ad', tags=['Domain Management'])


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ADError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get('/status')
def get_ad_status(
    _actor: User = Depends(require_permission('domain_management', 'read')),
) -> dict:
    cfg = config_service.load_config()
    return config_service.status_summary(cfg)


@router.get('/config')
def get_ad_config(
    _actor: User = Depends(require_superadmin),
) -> dict:
    return config_service.public_config(config_service.load_config())


@router.put('/config')
async def put_ad_config(
    payload: AdConfigIn,
    actor: User = Depends(require_superadmin),
    session: Session = Depends(get_session),
) -> dict:
    data = payload.model_dump(exclude={'bind_password'})
    if not [ou for ou in data['managed_ous'] if str(ou).strip()]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='At least one Managed OU is required.',
        )
    updated = _run(config_service.save_config, session, actor.id, data, payload.bind_password or None)
    await emit_event('ad.changed', {'scope': 'config'})
    return config_service.public_config(updated)


@router.post('/test')
def test_ad_connection(
    payload: AdTestIn,
    _actor: User = Depends(require_superadmin),
) -> dict:
    cfg = dict(config_service.load_config())
    cfg.update(payload.model_dump(exclude={'bind_password'}))
    result = _run(user_service.counts, cfg, payload.bind_password or None)
    return {'ok': True, **result}


@router.get('/browse')
def browse_domain_ous(
    base: str = '',
    _actor: User = Depends(require_superadmin),
) -> dict:
    cfg = config_service.load_config()
    return {
        'base': base or ad_dn.base_dn(cfg),
        'items': _run(user_service.browse_ous, cfg, base),
    }


@router.get('/ous')
def get_managed_ous(
    _actor: User = Depends(require_permission('domain_management', 'read')),
) -> list[dict]:
    return _run(user_service.list_ous, config_service.load_config())


@router.get('/users')
def get_ad_users(
    ou: str,
    sub: bool = False,
    _actor: User = Depends(require_permission('domain_management', 'read')),
) -> list[dict]:
    return _run(user_service.list_users, config_service.load_config(), ou, sub)


@router.get('/users/search')
def search_ad_users(
    q: str = '',
    _actor: User = Depends(require_permission('domain_management', 'read')),
) -> list[dict]:
    return _run(user_service.search_users, config_service.load_config(), q)


@router.post('/users', status_code=status.HTTP_201_CREATED)
async def create_ad_user(
    payload: AdUserCreate,
    actor: User = Depends(require_permission('domain_management', 'write')),
    session: Session = Depends(get_session),
) -> dict:
    res = _run(user_service.create_user, config_service.load_config(), payload.model_dump())
    record_audit(
        session,
        actor_user_id=actor.id,
        action='ad.user.created',
        target=res['logon'],
        detail={'dn': res['dn']},
    )
    session.commit()
    await emit_event('ad.changed', {'scope': 'users'})
    return res


@router.put('/users')
async def update_ad_user(
    payload: AdUserUpdate,
    actor: User = Depends(require_permission('domain_management', 'write')),
    session: Session = Depends(get_session),
) -> dict:
    res = _run(
        user_service.update_user,
        config_service.load_config(),
        payload.dn,
        payload.model_dump(exclude={'dn'}),
    )
    record_audit(
        session,
        actor_user_id=actor.id,
        action='ad.user.updated',
        target=payload.dn.split(',')[0][:120],
        detail={'dn': res['dn']},
    )
    session.commit()
    await emit_event('ad.changed', {'scope': 'users'})
    return res


async def _run_bulk_user_action(
    action: str,
    payload: AdDnList,
    actor: User,
    session: Session,
) -> list[dict]:
    res = _run(user_service.bulk_action, config_service.load_config(), payload.dns, action)
    for item in res:
        record_audit(
            session,
            actor_user_id=actor.id,
            action=f'ad.user.{action}',
            target=item['logon'][:120],
            detail={'dn': item['dn'], 'ok': item['ok'], 'error': item.get('error')},
        )
    session.commit()
    await emit_event('ad.changed', {'scope': 'users'})
    return res


@router.post('/users/unlock')
async def unlock_ad_users(
    payload: AdDnList,
    actor: User = Depends(require_permission('domain_management', 'write')),
    session: Session = Depends(get_session),
) -> list[dict]:
    return await _run_bulk_user_action('unlock', payload, actor, session)


@router.post('/users/enable')
async def enable_ad_users(
    payload: AdDnList,
    actor: User = Depends(require_permission('domain_management', 'write')),
    session: Session = Depends(get_session),
) -> list[dict]:
    return await _run_bulk_user_action('enable', payload, actor, session)


@router.post('/users/disable')
async def disable_ad_users(
    payload: AdDnList,
    actor: User = Depends(require_permission('domain_management', 'write')),
    session: Session = Depends(get_session),
) -> list[dict]:
    return await _run_bulk_user_action('disable', payload, actor, session)


@router.post('/users/reset-password')
async def reset_ad_user_password(
    payload: AdResetPassword,
    actor: User = Depends(require_permission('domain_management', 'write')),
    session: Session = Depends(get_session),
) -> dict:
    res = _run(
        user_service.reset_password,
        config_service.load_config(),
        payload.dn,
        payload.password,
        payload.must_change,
        payload.unlock,
    )
    # Plain password is never recorded in audit logs
    record_audit(
        session,
        actor_user_id=actor.id,
        action='ad.user.password_reset',
        target=res['logon'][:120],
        detail={'dn': res['dn'], 'must_change': payload.must_change, 'unlock': payload.unlock},
    )
    session.commit()
    await emit_event('ad.changed', {'scope': 'users'})
    return res


@router.get('/groups')
def get_ad_groups(
    ou: str,
    sub: bool = False,
    _actor: User = Depends(require_permission('domain_management', 'read')),
) -> list[dict]:
    return _run(group_service.list_groups, config_service.load_config(), ou, sub)


@router.get('/groups/detail')
def get_ad_group_detail(
    dn: str,
    _actor: User = Depends(require_permission('domain_management', 'read')),
) -> dict:
    return _run(group_service.get_group, config_service.load_config(), dn)


@router.get('/groups/candidates')
def search_ad_group_candidates(
    q: str = '',
    kind: str = 'user',
    ou: str = '',
    _actor: User = Depends(require_permission('domain_management', 'read')),
) -> list[dict]:
    return _run(group_service.search_candidates, config_service.load_config(), q, kind, ou)


@router.post('/groups', status_code=status.HTTP_201_CREATED)
async def create_ad_group(
    payload: AdGroupCreate,
    actor: User = Depends(require_permission('domain_management', 'write')),
    session: Session = Depends(get_session),
) -> dict:
    res = _run(group_service.create_group, config_service.load_config(), payload.model_dump())
    record_audit(
        session,
        actor_user_id=actor.id,
        action='ad.group.created',
        target=res['sam'][:120],
        detail={'dn': res['dn'], 'name': res['name']},
    )
    session.commit()
    await emit_event('ad.changed', {'scope': 'groups'})
    return res


@router.put('/groups')
async def update_ad_group(
    payload: AdGroupUpdate,
    actor: User = Depends(require_permission('domain_management', 'write')),
    session: Session = Depends(get_session),
) -> dict:
    res = _run(
        group_service.update_group,
        config_service.load_config(),
        payload.dn,
        payload.model_dump(exclude={'dn'}),
    )
    record_audit(
        session,
        actor_user_id=actor.id,
        action='ad.group.updated',
        target=res['sam'][:120],
        detail={'dn': res['dn'], 'name': res['name']},
    )
    session.commit()
    await emit_event('ad.changed', {'scope': 'groups'})
    return res


@router.put('/groups/members')
async def update_ad_group_members(
    payload: AdGroupMembersUpdate,
    actor: User = Depends(require_permission('domain_management', 'write')),
    session: Session = Depends(get_session),
) -> dict:
    res = _run(
        group_service.update_members,
        config_service.load_config(),
        payload.dn,
        payload.add_dns,
        payload.remove_dns,
    )
    record_audit(
        session,
        actor_user_id=actor.id,
        action='ad.group.members_updated',
        target=res['sam'][:120],
        detail={
            'dn': res['dn'],
            'added': res['added'],
            'removed': res['removed'],
            'added_labels': res['added_labels'][:10],
            'removed_labels': res['removed_labels'][:10],
        },
    )
    session.commit()
    await emit_event('ad.changed', {'scope': 'groups'})
    return res
