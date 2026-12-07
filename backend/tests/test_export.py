"""Excel (.xlsx) report export tests for Daily Activities and Projects."""

import io
import xml.etree.ElementTree as ET
import zipfile

from app.models import AccessLevel
from app.services.export_service import XLSX_MEDIA_TYPE

from tests.conftest import auth_headers


def _read_xlsx(raw_bytes: bytes) -> dict[str, str]:
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        names = set(zf.namelist())
        assert '[Content_Types].xml' in names
        assert '_rels/.rels' in names
        assert 'xl/workbook.xml' in names
        assert 'xl/styles.xml' in names
        assert 'xl/worksheets/sheet1.xml' in names
        assert 'xl/worksheets/sheet2.xml' in names
        contents = {}
        for name in names:
            text = zf.read(name).decode('utf-8')
            ET.fromstring(text)  # must be well-formed XML
            contents[name] = text
        return contents


def test_export_permissions(client, make_user):
    make_user('nobody')
    make_user('act_reader', permissions={'daily_activities': AccessLevel.read})
    make_user('prj_reader', permissions={'projects': AccessLevel.read})

    h_none, _ = auth_headers(client, 'nobody')
    h_act, _ = auth_headers(client, 'act_reader')
    h_prj, _ = auth_headers(client, 'prj_reader')

    assert client.get('/api/activities/export', headers=h_none).status_code == 403
    assert client.get('/api/projects/export', headers=h_none).status_code == 403

    res_act = client.get('/api/activities/export', headers=h_act)
    assert res_act.status_code == 200
    assert res_act.headers['content-type'].startswith(XLSX_MEDIA_TYPE)
    _read_xlsx(res_act.content)

    res_prj = client.get('/api/projects/export', headers=h_prj)
    assert res_prj.status_code == 200
    assert res_prj.headers['content-type'].startswith(XLSX_MEDIA_TYPE)
    _read_xlsx(res_prj.content)


def test_export_activities_content_and_filters(client, make_user):
    make_user('writer', permissions={'daily_activities': AccessLevel.write})
    worker = make_user('dev1')
    headers, _ = auth_headers(client, 'writer')

    cat_id = client.post('/api/activity-categories', json={'name': 'Disaster Recovery'}, headers=headers).json()['id']

    client.post(
        '/api/activities',
        json={
            'title': 'Backup DB & Verify <Prod>',
            'activity_date': '2026-12-03',
            'start_time': '09:00:00',
            'status': 'solved',
            'priority': 'high',
            'assignee_id': worker.id,
            'category_id': cat_id,
        },
        headers=headers,
    )
    client.post(
        '/api/activities',
        json={'title': 'Outside Range', 'activity_date': '2027-01-10', 'status': 'started'},
        headers=headers,
    )

    res = client.get(
        f'/api/activities/export?from=2026-12-01&to=2026-12-31&status=solved&category_id={cat_id}',
        headers=headers,
    )
    assert res.status_code == 200
    assert 'daily-activities-2026-12-01_to_2026-12-31.xlsx' in res.headers['content-disposition']

    sheets = _read_xlsx(res.content)
    sheet1 = sheets['xl/worksheets/sheet1.xml']
    sheet2 = sheets['xl/worksheets/sheet2.xml']
    assert 'Category' in sheet1
    assert 'Disaster Recovery' in sheet1
    assert 'Backup DB &amp; Verify &lt;Prod&gt;' in sheet1
    assert 'Solved' in sheet1
    assert 'Outside Range' not in sheet1
    assert 'Daily Activities Report' in sheet2


def test_export_projects_content(client, make_user):
    make_user('pm', permissions={'projects': AccessLevel.write})
    owner = make_user('lead')
    member = make_user('eng')
    headers, _ = auth_headers(client, 'pm')

    pid = client.post(
        '/api/projects',
        json={
            'name': 'Core Firewall Refresh',
            'start_date': '2026-12-01',
            'due_date': '2026-12-15',
            'status': 'in_progress',
            'owner_id': owner.id,
        },
        headers=headers,
    ).json()['id']
    client.post(
        f'/api/projects/{pid}/tasks',
        json={
            'phase': 'Execution',
            'title': 'Rack Firewall',
            'start_date': '2026-12-02',
            'due_date': '2026-12-05',
            'assignee_id': member.id,
        },
        headers=headers,
    )

    res = client.get('/api/projects/export', headers=headers)
    assert res.status_code == 200
    assert 'projects-report.xlsx' in res.headers['content-disposition']

    sheets = _read_xlsx(res.content)
    sheet1 = sheets['xl/worksheets/sheet1.xml']
    assert 'Core Firewall Refresh' in sheet1
    assert 'PRJ-' in sheet1
    assert 'In Progress' in sheet1
    assert 'Lead (@lead)' in sheet1
    assert 'Eng (@eng)' in sheet1

    res_member = client.get(f'/api/projects/export?participant_id={member.id}', headers=headers)
    assert res_member.status_code == 200
    assert 'Core Firewall Refresh' in _read_xlsx(res_member.content)['xl/worksheets/sheet1.xml']


def test_export_project_detail_has_gantt_and_details(client, make_user):
    make_user('pm', permissions={'projects': AccessLevel.write})
    worker = make_user('dev3')
    headers, _ = auth_headers(client, 'pm')

    pid = client.post(
        '/api/projects',
        json={
            'name': 'ERP Rollout',
            'description': 'Phase by phase rollout',
            'start_date': '2026-12-01',
            'due_date': '2026-12-15',
            'owner_id': worker.id,
        },
        headers=headers,
    ).json()['id']

    client.post(
        f'/api/projects/{pid}/tasks',
        json={
            'phase': 'Planning',
            'phase_color': 'teal',
            'title': 'Kickoff Workshop',
            'description': 'Align teams',
            'start_date': '2026-12-01',
            'due_date': '2026-12-04',
            'assignee_id': worker.id,
        },
        headers=headers,
    )
    client.post(
        f'/api/projects/{pid}/tasks',
        json={
            'phase': 'Execution',
            'phase_color': 'amber',
            'title': 'Deploy Staging',
            'start_date': '2026-12-05',
            'due_date': '2026-12-10',
            'status': 'cancelled',
        },
        headers=headers,
    )

    res = client.get(f'/api/projects/{pid}/export', headers=headers)
    assert res.status_code == 200
    assert 'tasks-report.xlsx' in res.headers['content-disposition']

    sheets = _read_xlsx(res.content)
    sheet1 = sheets['xl/worksheets/sheet1.xml']
    sheet2 = sheets['xl/worksheets/sheet2.xml']
    root1 = ET.fromstring(sheet1)
    children = [elem.tag.split('}')[-1] for elem in root1]
    assert 'mergeCells' in children
    assert children.index('sheetData') < children.index('mergeCells')  # strict OOXML tag order

    assert 'Timeline &amp; Stages Summary' in sheet1
    assert 'Stage Tasks (2)' in sheet1
    assert 'Planning' in sheet1
    assert 'Kickoff Workshop' in sheet1
    assert 'Deploy Staging' in sheet1
    assert 'Phase by phase rollout' in sheet1
    assert 'Closed At' not in sheet1
    assert 'Stage Breakdown' in sheet2
