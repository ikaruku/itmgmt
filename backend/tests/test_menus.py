"""Menu Management CRUD, permission enforcement, core menu protection, and WebSocket sync tests."""

from fastapi.testclient import TestClient

from app.models import AccessLevel
from tests.conftest import auth_headers


def test_menu_management_requires_permission(client: TestClient, make_user):
    make_user('viewer', permissions={'menu_management': AccessLevel.read})
    make_user('outsider', permissions={'domain_management': AccessLevel.read})

    outsider_headers, _ = auth_headers(client, 'outsider')
    assert client.get('/api/menus/manage', headers=outsider_headers).status_code == 403

    viewer_headers, _ = auth_headers(client, 'viewer')
    assert client.get('/api/menus/manage', headers=viewer_headers).status_code == 200
    assert (
        client.post(
            '/api/menus',
            headers=viewer_headers,
            json={
                'code': 'analytics',
                'name': 'Analytics',
                'group_name': 'Main Menu',
                'icon': 'trend',
                'path': '/analytics',
                'sort_order': 10,
                'is_active': True,
            },
        ).status_code
        == 403
    )


def test_admin_can_crud_menus_and_broadcasts_realtime(client: TestClient, make_user):
    make_user('admin_m', is_superadmin=True)
    headers, body = auth_headers(client, 'admin_m')

    with client.websocket_connect(f"/ws?token={body['access_token']}") as ws:
        assert ws.receive_json()['type'] == 'connected'

        # Create menu
        created = client.post(
            '/api/menus',
            headers=headers,
            json={
                'code': 'analytics',
                'name': 'Analytics',
                'group_name': 'Main Menu',
                'icon': 'trend',
                'path': '/analytics',
                'sort_order': 7,
                'is_active': True,
            },
        )
        assert created.status_code == 201
        menu_id = created.json()['id']

        evt = ws.receive_json()
        assert evt['type'] == 'menu.changed'
        assert evt['payload']['code'] == 'analytics'

        # Update menu
        updated = client.put(
            f'/api/menus/{menu_id}',
            headers=headers,
            json={
                'name': 'Business Analytics',
                'group_name': 'Main Menu',
                'icon': 'activity',
                'path': '/business-analytics',
                'sort_order': 8,
                'is_active': True,
            },
        )
        assert updated.status_code == 200
        assert updated.json()['name'] == 'Business Analytics'
        assert ws.receive_json()['type'] == 'menu.changed'

        # Toggle inactive hides from /api/menus/catalog but keeps in /api/menus/manage
        toggled = client.patch(f'/api/menus/{menu_id}/toggle-active', headers=headers)
        assert toggled.status_code == 200
        assert toggled.json()['is_active'] is False
        assert ws.receive_json()['type'] == 'menu.changed'

        catalog_codes = {m['code'] for m in client.get('/api/menus/catalog', headers=headers).json()}
        assert 'analytics' not in catalog_codes
        assert 'settings' not in catalog_codes
        assert 'menu_management' in catalog_codes

        # Delete custom menu
        deleted = client.delete(f'/api/menus/{menu_id}', headers=headers)
        assert deleted.status_code == 200
        assert ws.receive_json()['type'] == 'menu.changed'


def test_core_menus_cannot_be_deleted_or_deactivated(client: TestClient, make_user):
    make_user('admin_core', is_superadmin=True)
    headers, _ = auth_headers(client, 'admin_core')

    all_menus = client.get('/api/menus/manage', headers=headers).json()
    by_code = {m['code']: m for m in all_menus}

    for code in ('user_management', 'menu_management'):
        mid = by_code[code]['id']
        assert client.patch(f'/api/menus/{mid}/toggle-active', headers=headers).status_code == 400
        assert client.delete(f'/api/menus/{mid}', headers=headers).status_code == 400


def test_submenu_creation_rules_and_user_visibility(client: TestClient, make_user):
    make_user('admin_sub', is_superadmin=True)
    headers, _ = auth_headers(client, 'admin_sub')

    all_menus = client.get('/api/menus/manage', headers=headers).json()
    it_tools = next(m for m in all_menus if m['code'] == 'it_tools')

    # Default seeded child menu Domain Management is linked under IT Tools
    domain_mgmt = next(m for m in all_menus if m['code'] == 'domain_management')
    assert domain_mgmt['parent_id'] == it_tools['id']

    # Retired menus are not seeded
    by_code = {m['code']: m for m in all_menus}
    assert 'dashboard' not in by_code
    assert 'reports' not in by_code

    # Create another sub-menu under IT Tools
    sub_res = client.post(
        '/api/menus',
        headers=headers,
        json={
            'code': 'network_scan',
            'name': 'Network Scan',
            'group_name': 'Administration',  # must auto-align to parent's Main Menu
            'icon': 'activity',
            'path': '/it-tools/network-scan',
            'parent_id': it_tools['id'],
            'sort_order': 2,
            'is_active': True,
        },
    )
    assert sub_res.status_code == 201
    sub = sub_res.json()
    assert sub['parent_id'] == it_tools['id']
    assert sub['group_name'] == it_tools['group_name']

    # Cannot nest a 2nd-level sub-menu under a sub-menu
    deep_res = client.post(
        '/api/menus',
        headers=headers,
        json={
            'code': 'deep_tool',
            'name': 'Deep Tool',
            'group_name': 'Main Menu',
            'icon': 'file',
            'path': '/it-tools/network-scan/deep',
            'parent_id': sub['id'],
            'sort_order': 1,
            'is_active': True,
        },
    )
    assert deep_res.status_code == 400

    # Parent with sub-menus cannot be deleted or turned into a sub-menu
    assert client.delete(f"/api/menus/{it_tools['id']}", headers=headers).status_code == 400

    # User granted access ONLY to the sub-menu receives both sub-menu and parent container in /api/menus
    make_user('domain_viewer', permissions={'domain_management': AccessLevel.read})
    viewer_headers, _ = auth_headers(client, 'domain_viewer')
    viewer_codes = {m['code'] for m in client.get('/api/menus', headers=viewer_headers).json()}
    assert viewer_codes == {'it_tools', 'domain_management'}
