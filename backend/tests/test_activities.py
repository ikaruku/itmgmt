"""Daily activities: permissions, CRUD, status handling (started/in_progress/solved), assignee rules."""

from app.models import AccessLevel

from tests.conftest import auth_headers

PAYLOAD = {'title': 'Check server', 'activity_date': '2026-12-03', 'priority': 'high'}


def _writer(make_user):
    make_user('writer', permissions={'daily_activities': AccessLevel.write})
    return 'writer'


def test_no_permission_is_forbidden(client, make_user):
    make_user('nobody')
    headers, _ = auth_headers(client, 'nobody')
    assert client.get('/api/activities', headers=headers).status_code == 403
    assert client.get('/api/assignable-users', headers=headers).status_code == 403


def test_read_only_cannot_write(client, make_user):
    make_user('reader', permissions={'daily_activities': AccessLevel.read})
    headers, _ = auth_headers(client, 'reader')
    assert client.get('/api/activities', headers=headers).status_code == 200
    assert client.get('/api/assignable-users', headers=headers).status_code == 200
    assert client.post('/api/activities', json=PAYLOAD, headers=headers).status_code == 403


def test_crud_and_status_flow(client, make_user):
    headers, _ = auth_headers(client, _writer(make_user))

    res = client.post('/api/activities', json=PAYLOAD, headers=headers)
    assert res.status_code == 201, res.text
    created = res.json()
    assert created['status'] == 'started'
    assert created['closed_at'] is None

    activity_id = created['id']
    res = client.patch(f'/api/activities/{activity_id}/status', json={'status': 'solved'}, headers=headers)
    assert res.status_code == 200
    assert res.json()['closed_at'] is not None

    # Reopening clears closed_at
    res = client.patch(f'/api/activities/{activity_id}/status', json={'status': 'in_progress'}, headers=headers)
    assert res.json()['closed_at'] is None

    # Retired statuses are rejected
    for retired in ('accepted', 'completed', 'cancelled'):
        bad = client.patch(f'/api/activities/{activity_id}/status', json={'status': retired}, headers=headers)
        assert bad.status_code == 422

    res = client.put(f'/api/activities/{activity_id}', json={**PAYLOAD, 'title': 'Renamed'}, headers=headers)
    assert res.json()['title'] == 'Renamed'

    res = client.get('/api/activities?from=2026-12-01&to=2026-12-31', headers=headers)
    assert activity_id in [a['id'] for a in res.json()]
    res = client.get('/api/activities?from=2099-01-01', headers=headers)
    assert activity_id not in [a['id'] for a in res.json()]

    assert client.delete(f'/api/activities/{activity_id}', headers=headers).status_code == 200
    assert activity_id not in [a['id'] for a in client.get('/api/activities', headers=headers).json()]


def test_assignee_must_be_active_user(client, make_user):
    headers, _ = auth_headers(client, _writer(make_user))
    inactive = make_user('sleepy', is_active=False)
    active = make_user('worker')

    bad = client.post('/api/activities', json={**PAYLOAD, 'assignee_id': inactive.id}, headers=headers)
    assert bad.status_code == 400

    ok = client.post('/api/activities', json={**PAYLOAD, 'assignee_id': active.id}, headers=headers)
    assert ok.status_code == 201
    assert ok.json()['assignee']['username'] == 'worker'

    users = client.get('/api/assignable-users', headers=headers).json()
    usernames = [u['username'] for u in users]
    assert 'worker' in usernames and 'sleepy' not in usernames
    assert 'email' not in users[0]


def test_end_time_before_start_time_rejected(client, make_user):
    headers, _ = auth_headers(client, _writer(make_user))
    res = client.post(
        '/api/activities', json={**PAYLOAD, 'start_time': '10:00:00', 'end_time': '09:00:00'}, headers=headers
    )
    assert res.status_code == 422
