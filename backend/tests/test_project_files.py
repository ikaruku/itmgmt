"""Project multi-file upload, download, delete, validation, and permission tests."""

from app.core.config import settings
from app.models import AccessLevel

from tests.conftest import auth_headers

PAYLOAD = {'name': 'Data Migration', 'start_date': '2026-12-01', 'due_date': '2026-12-20'}


def test_multi_file_upload_download_delete_and_permissions(client, make_user, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'upload_dir', str(tmp_path))

    make_user('nobody')
    make_user('reader', permissions={'projects': AccessLevel.read})
    make_user('writer', permissions={'projects': AccessLevel.write})

    h_none, _ = auth_headers(client, 'nobody')
    h_read, _ = auth_headers(client, 'reader')
    h_write, _ = auth_headers(client, 'writer')

    pid = client.post('/api/projects', json=PAYLOAD, headers=h_write).json()['id']

    # Read-only cannot upload
    res = client.post(
        f'/api/projects/{pid}/files',
        files=[('files', ('spec.pdf', b'%PDF-1.4 sample', 'application/pdf'))],
        headers=h_read,
    )
    assert res.status_code == 403

    # Multi-file upload (Excel + Word + PDF)
    upload_res = client.post(
        f'/api/projects/{pid}/files',
        files=[
            ('files', ('budget.xlsx', b'xlsx-bytes', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')),
            ('files', ('notes.docx', b'docx-bytes', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')),
            ('files', ('guide.pdf', b'%PDF-1.4 guide', 'application/pdf')),
        ],
        headers=h_write,
    )
    assert upload_res.status_code == 201, upload_res.text
    uploaded = upload_res.json()
    assert len(uploaded) == 3
    assert {f['original_name'] for f in uploaded} == {'budget.xlsx', 'notes.docx', 'guide.pdf'}

    # Detail includes files
    detail = client.get(f'/api/projects/{pid}', headers=h_read).json()
    assert len(detail['files']) == 3

    # No-permission user cannot download; Read user can download
    file_id = uploaded[0]['id']
    assert client.get(f'/api/projects/{pid}/files/{file_id}/download', headers=h_none).status_code == 403
    dl = client.get(f'/api/projects/{pid}/files/{file_id}/download', headers=h_read)
    assert dl.status_code == 200
    assert 'attachment' in dl.headers['content-disposition']

    # Read-only cannot delete; Write user can delete (removes from disk too)
    assert client.delete(f'/api/projects/{pid}/files/{file_id}', headers=h_read).status_code == 403
    assert client.delete(f'/api/projects/{pid}/files/{file_id}', headers=h_write).status_code == 200
    assert len(client.get(f'/api/projects/{pid}', headers=h_read).json()['files']) == 2

    # Deleting project cleans up remaining files on disk
    project_folder = tmp_path / 'projects' / str(pid)
    assert project_folder.exists()
    assert client.delete(f'/api/projects/{pid}', headers=h_write).status_code == 200
    assert not project_folder.exists()


def test_disallowed_extension_and_size_limit_rejected(client, make_user, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'upload_dir', str(tmp_path))
    monkeypatch.setattr(settings, 'max_upload_mb', 1)
    make_user('writer', permissions={'projects': AccessLevel.write})
    h_write, _ = auth_headers(client, 'writer')

    pid = client.post('/api/projects', json=PAYLOAD, headers=h_write).json()['id']

    bad_ext = client.post(
        f'/api/projects/{pid}/files',
        files=[('files', ('malware.exe', b'MZ', 'application/octet-stream'))],
        headers=h_write,
    )
    assert bad_ext.status_code == 400

    too_big = client.post(
        f'/api/projects/{pid}/files',
        files=[('files', ('big.pdf', b'x' * (1024 * 1024 + 10), 'application/pdf'))],
        headers=h_write,
    )
    assert too_big.status_code == 413
    # No orphan files left behind when upload fails
    project_folder = tmp_path / 'projects' / str(pid)
    assert list(project_folder.glob('*')) == []
