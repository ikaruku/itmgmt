"""Tests for Domain Management (AD Admin): permissions, .env-only storage, OU scope, and group/user CRUD."""

import ctypes
import os
from unittest.mock import patch

from fastapi.testclient import TestClient
from ldap3 import MODIFY_ADD, MODIFY_DELETE
import pytest

from app.core import config as core_config
from app.core.config import settings
from app.models import AccessLevel
from app.services.ad import dn as ad_dn
from app.services.ad import group_service, ldap_client, user_service
from tests.conftest import auth_headers


@pytest.fixture()
def isolated_env(tmp_path, monkeypatch):
    """Redirect `ENV_FILE` to a temp `.env` so tests never overwrite real `backend/.env`."""
    env_file = tmp_path / '.env'
    env_file.write_text('POSTGRES_HOST=localhost\nAD_BIND_PASSWORD=OldPass\n', encoding='utf-8')
    if os.name == 'nt':
        ctypes.windll.kernel32.SetFileAttributesW(str(env_file), 0x02)
    monkeypatch.setattr(core_config, 'ENV_FILE', env_file)
    monkeypatch.setattr(settings, 'ad_bind_password', 'OldPass')
    return env_file


class FakeLdapConn:
    def __init__(self, entries=None):
        self.entries = entries or {}
        self.response = []
        self.server = 'ldaps://dc01.corp.local:636'
        self.add_calls = []
        self.modify_calls = []
        self.modify_dn_calls = []
        self.delete_calls = []
        self.unbound = False
        self.result = {'description': 'success', 'message': ''}
        self.extend = type('Ext', (), {})()
        self.extend.microsoft = type('Ms', (), {'modify_password': lambda _s, _dn, _pw: True})()
        self.extend.standard = type('Std', (), {'paged_search': self._paged_search})()

    def _paged_search(self, base, flt, search_scope=None, attributes=None, paged_size=500, generator=False):
        self.search(base, flt, search_scope=search_scope, attributes=attributes)
        return list(self.response)

    def search(self, search_base, search_filter, search_scope=None, attributes=None, size_limit=0):
        self.response = []
        if '(sAMAccountName=' in search_filter and search_base.startswith('DC='):
            sam = search_filter.split('(sAMAccountName=', 1)[1].split(')', 1)[0]
            for dn, entry in self.entries.items():
                if entry['attributes'].get('sAMAccountName') == sam:
                    self.response.append({'type': 'searchResEntry', 'dn': dn, 'attributes': entry['attributes']})
            return True
        if '(objectClass=organizationalUnit)' in search_filter:
            for dn, entry in self.entries.items():
                if 'OU=' in dn and 'CN=' not in dn:
                    self.response.append({'type': 'searchResEntry', 'dn': dn, 'attributes': entry['attributes']})
            return True
        if '(objectClass=group)' == search_filter and search_base in self.entries:
            entry = self.entries[search_base]
            self.response = [{'type': 'searchResEntry', 'dn': search_base, 'attributes': entry['attributes']}]
            return True
        if '(objectClass=group)' in search_filter or 'objectCategory=person' in search_filter:
            want_user = 'objectCategory=person' in search_filter
            want_group = '(objectClass=group)' in search_filter
            for dn, entry in self.entries.items():
                if not dn.lower().endswith(search_base.lower()):
                    continue
                is_group = 'groupType' in entry['attributes']
                if (is_group and want_group) or (not is_group and want_user):
                    self.response.append({'type': 'searchResEntry', 'dn': dn, 'attributes': entry['attributes']})
            return True
        if search_base in self.entries:
            entry = self.entries[search_base]
            self.response = [{'type': 'searchResEntry', 'dn': search_base, 'attributes': entry['attributes']}]
            return True
        return False

    def add(self, dn, object_class, attributes):
        self.add_calls.append((dn, object_class, attributes))
        return True

    def modify(self, dn, changes):
        self.modify_calls.append((dn, changes))
        return True

    def modify_dn(self, dn, relative_dn, new_superior=None):
        self.modify_dn_calls.append((dn, relative_dn, new_superior))
        return True

    def delete(self, dn):
        self.delete_calls.append(dn)
        return True

    def unbind(self):
        self.unbound = True


def test_domain_management_permission_matrix(client: TestClient, make_user, isolated_env):
    make_user('outsider', permissions={'user_management': AccessLevel.read})
    make_user('ad_reader', permissions={'domain_management': AccessLevel.read})
    make_user('ad_writer', permissions={'domain_management': AccessLevel.write})
    make_user('ad_super', is_superadmin=True)

    outsider_h, _ = auth_headers(client, 'outsider')
    reader_h, _ = auth_headers(client, 'ad_reader')
    writer_h, _ = auth_headers(client, 'ad_writer')
    super_h, _ = auth_headers(client, 'ad_super')

    # Outsider blocked even on status
    assert client.get('/api/ad/status', headers=outsider_h).status_code == 403

    # Reader can view status, blocked from writes and superadmin config
    assert client.get('/api/ad/status', headers=reader_h).status_code == 200
    assert client.get('/api/ad/config', headers=reader_h).status_code == 403
    assert (
        client.post(
            '/api/ad/users',
            headers=reader_h,
            json={'ou': 'OU=IT,DC=corp,DC=local', 'logon': 'jdoe', 'password': 'SecretPass!1'},
        ).status_code
        == 403
    )
    assert (
        client.post(
            '/api/ad/groups',
            headers=reader_h,
            json={'ou': 'OU=IT,DC=corp,DC=local', 'name': 'IT Helpdesk'},
        ).status_code
        == 403
    )

    # Writer cannot access superadmin-only settings/test/browse
    assert client.get('/api/ad/config', headers=writer_h).status_code == 403
    assert (
        client.put(
            '/api/ad/config',
            headers=writer_h,
            json={'dc_host': 'dc01.corp.local', 'managed_ous': ['OU=IT,DC=corp,DC=local']},
        ).status_code
        == 403
    )

    # Superadmin can view & update AD config saved directly to `.env`
    cfg_res = client.put(
        '/api/ad/config',
        headers=super_h,
        json={
            'dc_host': 'dc01.corp.local',
            'port': 636,
            'security': 'ldaps',
            'domain': 'corp.local',
            'bind_user': r'corp\svc_portal',
            'managed_ous': ['OU=IT, DC=corp, DC=local'],
        },
    )
    assert cfg_res.status_code == 200
    body = cfg_res.json()
    assert body['managed_ous'] == ['OU=IT,DC=corp,DC=local']
    assert body['bind_user'] == r'corp\svc_portal'
    assert body['base_dn'] == 'DC=corp,DC=local'
    assert 'bind_password' not in body


def test_env_bind_password_used_without_db_storage(isolated_env, monkeypatch):
    if os.name == 'nt':
        ctypes.windll.kernel32.SetFileAttributesW(str(isolated_env), 0x80)
    isolated_env.write_text('POSTGRES_HOST=localhost\n', encoding='utf-8')
    monkeypatch.setattr(settings, 'ad_bind_password', '')
    assert ldap_client.get_bind_password() == ''

    isolated_env.write_text('AD_BIND_PASSWORD=EnvOnlySecret!123\n', encoding='utf-8')
    assert ldap_client.get_bind_password() == 'EnvOnlySecret!123'
    assert ldap_client.get_bind_password('TransientTest!456') == 'TransientTest!456'


def test_put_config_persists_all_ad_settings_to_env_only(client: TestClient, make_user, isolated_env):
    make_user('boss_env', is_superadmin=True)
    headers, _ = auth_headers(client, 'boss_env')

    new_secret = 'P@ss#word! 2026'
    res = client.put(
        '/api/ad/config',
        headers=headers,
        json={
            'dc_host': '10.37.10.10',
            'dc_backup': '10.37.10.11',
            'port': 636,
            'security': 'ldaps',
            'verify_cert': False,
            'ca_cert': '',
            'timeout': 15,
            'domain': 'stella.com.hk',
            'netbios': 'STELLA',
            'managed_ous': ['OU=J4,OU=NK,OU=Stella Group,DC=stella,DC=com,DC=hk'],
            'bind_user': r'stella\admin.gvm',
            'upn_suffix': '@stella.com.hk',
            'default_ou': 'OU=J4,OU=NK,OU=Stella Group,DC=stella,DC=com,DC=hk',
            'logon_format': '{first}.{last}',
            'password_min_length': 10,
            'must_change': False,
            'enable_new': True,
            'bind_password': new_secret,
        },
    )
    assert res.status_code == 200
    assert res.json()['password_set'] is True
    assert settings.ad_bind_password == new_secret

    # Verify `.env` contains all AD parameters while preserving existing vars
    env_text = isolated_env.read_text(encoding='utf-8')
    assert 'POSTGRES_HOST=localhost' in env_text
    assert 'AD_DC_HOST=10.37.10.10' in env_text
    assert 'AD_DOMAIN=stella.com.hk' in env_text
    assert 'OldPass' not in env_text

    reloaded = core_config.Settings(
        _env_file=isolated_env,
        postgres_db='x',
        postgres_user='x',
        postgres_password='x',
        jwt_secret='x',
        admin_default_password='x',
    )
    assert reloaded.ad_dc_host == '10.37.10.10'
    assert reloaded.ad_bind_user == r'stella\admin.gvm'
    assert reloaded.ad_managed_ous == 'OU=J4,OU=NK,OU=Stella Group,DC=stella,DC=com,DC=hk'
    assert reloaded.ad_password_min_length == 10
    assert reloaded.ad_must_change is False
    assert reloaded.ad_bind_password == new_secret

    # GET /api/ad/config reads from `.env` and never exposes password
    fetched = client.get('/api/ad/config', headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()['dc_host'] == '10.37.10.10'
    assert fetched.json()['bind_user'] == r'stella\admin.gvm'
    assert 'bind_password' not in fetched.json()

    # Password is never present in audit logs
    logs = client.get('/api/audit-logs', headers=headers).json()
    assert new_secret not in str(logs)


def test_dn_scope_and_group_user_operations():
    cfg = {
        'dc_host': 'dc01.corp.local',
        'port': 636,
        'security': 'ldaps',
        'timeout': 10,
        'domain': 'corp.local',
        'bind_user': 'svc_portal@corp.local',
        'managed_ous': ['OU=J4,DC=corp,DC=local'],
        'password_min_length': 8,
    }
    assert ad_dn.in_scope('CN=Alice,OU=IT,OU=J4,DC=corp,DC=local', cfg) is True
    assert ad_dn.in_scope('CN=Admin,CN=Users,DC=corp,DC=local', cfg) is False

    grp_dn = 'CN=IT Support,OU=IT,OU=J4,DC=corp,DC=local'
    alice_dn = 'CN=Alice,OU=IT,OU=J4,DC=corp,DC=local'
    bob_dn = 'CN=Bob,OU=IT,OU=J4,DC=corp,DC=local'
    hr_dn = 'CN=HRUser,OU=HR,OU=J4,DC=corp,DC=local'
    fake = FakeLdapConn(
        entries={
            grp_dn: {
                'attributes': {
                    'cn': 'IT Support',
                    'sAMAccountName': 'it-support',
                    'groupType': -2147483646,
                    'member': [alice_dn],
                }
            },
            alice_dn: {
                'attributes': {
                    'cn': 'Alice',
                    'sAMAccountName': 'alice',
                    'userAccountControl': 512,
                }
            },
            hr_dn: {
                'attributes': {
                    'cn': 'HRUser',
                    'sAMAccountName': 'hruser',
                    'userAccountControl': 512,
                }
            },
        }
    )

    with patch('app.services.ad.group_service.connect', return_value=fake):
        res = group_service.update_members(cfg, grp_dn, add_dns=[bob_dn, alice_dn], remove_dns=[alice_dn])
        assert res['added'] == 1
        assert res['removed'] == 1
        assert fake.modify_calls == [
            (grp_dn, {'member': [(MODIFY_ADD, [bob_dn])]}),
            (grp_dn, {'member': [(MODIFY_DELETE, [alice_dn])]}),
        ]
        assert fake.unbound is True

        # Scoped candidate search only searches within the specified OU
        it_ou = 'OU=IT,OU=J4,DC=corp,DC=local'
        cands = group_service.search_candidates(cfg, q='', kind='user', ou=it_ou)
        assert len(cands) == 1
        assert cands[0]['dn'] == alice_dn
        with pytest.raises(ad_dn.ADError):
            group_service.search_candidates(cfg, q='', kind='user', ou='OU=Outside,DC=corp,DC=local')

    fake_user_conn = FakeLdapConn()
    with patch('app.services.ad.user_service.connect', return_value=fake_user_conn):
        created = user_service.create_user(
            cfg,
            {
                'ou': 'OU=IT,OU=J4,DC=corp,DC=local',
                'first': 'Budi',
                'last': 'Santoso',
                'logon': 'budi.santoso',
                'password': 'TempPassword!1',
                'must_change': True,
                'enabled': True,
            },
        )
        assert created['logon'] == 'budi.santoso'
        assert len(fake_user_conn.add_calls) == 1
        assert fake_user_conn.unbound is True


def test_ad_reset_password_audit_never_logs_secret(client: TestClient, make_user, isolated_env):
    make_user('boss_ad', is_superadmin=True)
    headers, _ = auth_headers(client, 'boss_ad')

    client.put(
        '/api/ad/config',
        headers=headers,
        json={
            'dc_host': 'dc01.corp.local',
            'port': 636,
            'security': 'ldaps',
            'domain': 'corp.local',
            'bind_user': 'svc@corp.local',
            'managed_ous': ['OU=IT,DC=corp,DC=local'],
        },
    )

    secret_pw = 'SuperSecretReset#99'
    with patch(
        'app.services.ad.user_service.reset_password',
        return_value={'dn': 'CN=John,OU=IT,DC=corp,DC=local', 'logon': 'john'},
    ):
        res = client.post(
            '/api/ad/users/reset-password',
            headers=headers,
            json={
                'dn': 'CN=John,OU=IT,DC=corp,DC=local',
                'password': secret_pw,
                'must_change': True,
                'unlock': True,
            },
        )
    assert res.status_code == 200
    logs = client.get('/api/audit-logs', headers=headers).json()
    assert any(entry['action'] == 'ad.user.password_reset' for entry in logs)
    assert secret_pw not in str(logs)
