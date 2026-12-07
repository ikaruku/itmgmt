"""Projects: permissions, CRUD, members, status, timeline filter, owner delete guard."""

from app.models import AccessLevel

from tests.conftest import auth_headers

PAYLOAD = {'name': 'Network Upgrade', 'start_date': '2026-12-01', 'due_date': '2026-12-20'}


def _writer(make_user):
    make_user('pm', permissions={'projects': AccessLevel.write, 'users': AccessLevel.write})
    return 'pm'


def test_permissions(client, make_user):
    make_user('nobody')
    make_user('reader', permissions={'projects': AccessLevel.read})
    h_none, _ = auth_headers(client, 'nobody')
    h_read, _ = auth_headers(client, 'reader')
    assert client.get('/api/projects', headers=h_none).status_code == 403
    assert client.get('/api/projects', headers=h_read).status_code == 200
    assert client.post('/api/projects', json=PAYLOAD, headers=h_read).status_code == 403
    assert client.get('/api/assignable-users', headers=h_read).status_code == 200


def test_create_with_owner_and_codes(client, make_user):
    headers, _ = auth_headers(client, _writer(make_user))
    owner = make_user('owner1')
    stage_user = make_user('member1')

    res = client.post(
        '/api/projects',
        json={**PAYLOAD, 'owner_id': owner.id},
        headers=headers,
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body['code'].startswith('PRJ-')
    assert body['owner']['username'] == 'owner1'
    assert body['members'] == []

    # Assigning a user to a stage task automatically includes them in the project's assignees
    client.post(
        f"/api/projects/{body['id']}/tasks",
        json={
            'phase': 'Planning',
            'title': 'Prep',
            'start_date': '2026-12-01',
            'due_date': '2026-12-05',
            'assignee_id': stage_user.id,
        },
        headers=headers,
    )
    updated = next(p for p in client.get('/api/projects', headers=headers).json() if p['id'] == body['id'])
    assert [m['username'] for m in updated['members']] == ['member1']

    second = client.post('/api/projects', json=PAYLOAD, headers=headers).json()
    assert second['code'] != body['code']


def test_update_status_and_delete(client, make_user):
    headers, _ = auth_headers(client, _writer(make_user))
    owner_b = make_user('ub')
    pid = client.post('/api/projects', json=PAYLOAD, headers=headers).json()['id']

    res = client.put(f'/api/projects/{pid}', json={**PAYLOAD, 'owner_id': owner_b.id}, headers=headers)
    assert res.json()['owner']['username'] == 'ub'

    res = client.patch(f'/api/projects/{pid}/status', json={'status': 'completed'}, headers=headers)
    assert res.json()['closed_at'] is not None
    res = client.patch(f'/api/projects/{pid}/status', json={'status': 'started'}, headers=headers)
    assert res.json()['closed_at'] is None

    assert client.delete(f'/api/projects/{pid}', headers=headers).status_code == 200
    assert pid not in [p['id'] for p in client.get('/api/projects', headers=headers).json()]


def test_validation(client, make_user):
    headers, _ = auth_headers(client, _writer(make_user))
    inactive = make_user('gone', is_active=False)

    bad_dates = {**PAYLOAD, 'start_date': '2026-12-20', 'due_date': '2026-12-01'}
    assert client.post('/api/projects', json=bad_dates, headers=headers).status_code == 422
    assert client.post('/api/projects', json={**PAYLOAD, 'owner_id': inactive.id}, headers=headers).status_code == 400


def test_timeline_overlap_filter(client, make_user):
    headers, _ = auth_headers(client, _writer(make_user))
    pid = client.post(
        '/api/projects',
        json={'name': 'Future Window', 'start_date': '2099-12-01', 'due_date': '2099-12-20'},
        headers=headers,
    ).json()['id']
    assert pid in [p['id'] for p in client.get('/api/projects?from=2099-12-15&to=2099-12-31', headers=headers).json()]
    assert pid not in [p['id'] for p in client.get('/api/projects?from=2099-11-01&to=2099-11-30', headers=headers).json()]
    assert pid not in [p['id'] for p in client.get('/api/projects?from=2100-01-01', headers=headers).json()]


def test_activity_can_link_to_project(client, make_user):
    make_user('both', permissions={'projects': AccessLevel.write, 'daily_activities': AccessLevel.write})
    headers, _ = auth_headers(client, 'both')
    pid = client.post('/api/projects', json=PAYLOAD, headers=headers).json()['id']
    act = client.post(
        '/api/activities',
        json={'title': 'Install switch', 'activity_date': '2026-12-05', 'project_id': pid},
        headers=headers,
    )
    assert act.status_code == 201
    assert act.json()['project']['id'] == pid
    bad = client.post(
        '/api/activities',
        json={'title': 'x', 'activity_date': '2026-12-05', 'project_id': 99999},
        headers=headers,
    )
    assert bad.status_code == 400


def test_cannot_delete_user_who_owns_open_project(client, make_user):
    headers, _ = auth_headers(client, _writer(make_user))
    owner = make_user('boss')
    pid = client.post('/api/projects', json={**PAYLOAD, 'owner_id': owner.id}, headers=headers).json()['id']

    assert client.delete(f'/api/users/{owner.id}', headers=headers).status_code == 400

    client.patch(f'/api/projects/{pid}/status', json={'status': 'cancelled'}, headers=headers)
    assert client.delete(f'/api/users/{owner.id}', headers=headers).status_code == 200
    target = next(p for p in client.get('/api/projects', headers=headers).json() if p['id'] == pid)
    assert target['owner'] is None


def test_project_detail_tasks_and_export(client, make_user):
    make_user('reader', permissions={'projects': AccessLevel.read})
    headers, _ = auth_headers(client, _writer(make_user))
    h_read, _ = auth_headers(client, 'reader')
    assignee = make_user('dev2')

    pid = client.post('/api/projects', json=PAYLOAD, headers=headers).json()['id']

    # Read-only cannot create tasks
    task_payload = {
        'phase': 'Planning',
        'phase_color': 'teal',
        'title': 'Plan initiated',
        'start_date': '2026-12-01',
        'due_date': '2026-12-05',
        'assignee_id': assignee.id,
        'sort_order': 1,
    }
    assert client.post(f'/api/projects/{pid}/tasks', json=task_payload, headers=h_read).status_code == 403

    created = client.post(f'/api/projects/{pid}/tasks', json=task_payload, headers=headers)
    assert created.status_code == 201, created.text
    tid = created.json()['id']
    assert created.json()['phase'] == 'Planning'
    assert created.json()['assignee']['username'] == 'dev2'

    # Invalid date range rejected
    assert (
        client.post(
            f'/api/projects/{pid}/tasks',
            json={**task_payload, 'start_date': '2026-12-10', 'due_date': '2026-12-01'},
            headers=headers,
        ).status_code
        == 422
    )

    # Status toggle updates closed_at
    res = client.patch(f'/api/projects/{pid}/tasks/{tid}/status', json={'status': 'completed'}, headers=headers)
    assert res.status_code == 200
    assert res.json()['closed_at'] is not None

    # Update task
    res = client.put(
        f'/api/projects/{pid}/tasks/{tid}',
        json={**task_payload, 'phase': 'Execution', 'phase_color': 'amber', 'title': 'Design phase'},
        headers=headers,
    )
    assert res.json()['phase'] == 'Execution'
    assert res.json()['phase_color'] == 'amber'

    # Detail returns tasks
    detail = client.get(f'/api/projects/{pid}', headers=h_read)
    assert detail.status_code == 200
    assert [t['title'] for t in detail.json()['tasks']] == ['Design phase']

    # Detail Excel export works for read-only user
    export = client.get(f'/api/projects/{pid}/export', headers=h_read)
    assert export.status_code == 200
    assert 'tasks-report.xlsx' in export.headers['content-disposition']

    # Delete task
    assert client.delete(f'/api/projects/{pid}/tasks/{tid}', headers=headers).status_code == 200
    assert client.get(f'/api/projects/{pid}', headers=h_read).json()['tasks'] == []


def test_task_extending_beyond_project_dates_auto_expands_project(client, make_user):
    headers, _ = auth_headers(client, _writer(make_user))
    pid = client.post('/api/projects', json=PAYLOAD, headers=headers).json()['id']  # 2026-12-01 .. 2026-12-20

    # Creating a task that ends later expands project.due_date
    t = client.post(
        f'/api/projects/{pid}/tasks',
        json={'phase': 'Execution', 'title': 'Late stage', 'start_date': '2026-12-15', 'due_date': '2027-01-08'},
        headers=headers,
    ).json()
    detail = client.get(f'/api/projects/{pid}', headers=headers).json()
    assert detail['start_date'] == '2026-12-01'
    assert detail['due_date'] == '2027-01-08'

    # Updating a task to start earlier expands project.start_date
    client.put(
        f"/api/projects/{pid}/tasks/{t['id']}",
        json={'phase': 'Execution', 'title': 'Early stage', 'start_date': '2026-11-25', 'due_date': '2027-01-10'},
        headers=headers,
    )
    detail = client.get(f'/api/projects/{pid}', headers=headers).json()
    assert detail['start_date'] == '2026-11-25'
    assert detail['due_date'] == '2027-01-10'


def test_project_tasks_reorder_and_permissions(client, make_user):
    make_user('reader', permissions={'projects': AccessLevel.read})
    headers, _ = auth_headers(client, _writer(make_user))
    h_read, _ = auth_headers(client, 'reader')
    pid = client.post('/api/projects', json=PAYLOAD, headers=headers).json()['id']

    t1 = client.post(
        f'/api/projects/{pid}/tasks',
        json={'phase': 'Execution', 'title': 'Task Late', 'start_date': '2026-12-10', 'due_date': '2026-12-15'},
        headers=headers,
    ).json()
    t2 = client.post(
        f'/api/projects/{pid}/tasks',
        json={'phase': 'Execution', 'title': 'Task Early', 'start_date': '2026-12-01', 'due_date': '2026-12-05'},
        headers=headers,
    ).json()

    # Initial order appends sequentially (1, 2)
    detail = client.get(f'/api/projects/{pid}', headers=h_read).json()
    assert [t['id'] for t in detail['tasks']] == [t1['id'], t2['id']]

    # Read-only cannot reorder
    assert (
        client.put(f'/api/projects/{pid}/tasks/reorder', json={'task_ids': [t2['id'], t1['id']]}, headers=h_read)
        .status_code
        == 403
    )

    # Incomplete or invalid task list rejected
    assert (
        client.put(f'/api/projects/{pid}/tasks/reorder', json={'task_ids': [t2['id']]}, headers=headers).status_code
        == 400
    )

    # Reorder persists sort_order and returned task sequence
    reordered = client.put(
        f'/api/projects/{pid}/tasks/reorder',
        json={'task_ids': [t2['id'], t1['id']]},
        headers=headers,
    )
    assert reordered.status_code == 200
    assert [t['id'] for t in reordered.json()] == [t2['id'], t1['id']]
    assert [t['sort_order'] for t in reordered.json()] == [1, 2]

    detail = client.get(f'/api/projects/{pid}', headers=h_read).json()
    assert [t['id'] for t in detail['tasks']] == [t2['id'], t1['id']]

    # Adding another task appends after existing sorted order
    t3 = client.post(
        f'/api/projects/{pid}/tasks',
        json={'phase': 'Execution', 'title': 'Task Third', 'start_date': '2026-12-03', 'due_date': '2026-12-04'},
        headers=headers,
    ).json()
    detail = client.get(f'/api/projects/{pid}', headers=h_read).json()
    assert [t['id'] for t in detail['tasks']] == [t2['id'], t1['id'], t3['id']]
