"""Asset Inventory tests: master data, dynamic category fields, Purchase/Transfer/Return, attachments, IP usage, permissions."""

import zipfile
from io import BytesIO
from uuid import uuid4

import pytest

from app.core.config import settings
from app.models import AccessLevel
from tests.conftest import auth_headers

BASE = '/api/inventory'
ALL_WRITE = {
    'inventory_master': AccessLevel.write,
    'inventory_baseline': AccessLevel.write,
    'inventory_assets': AccessLevel.write,
    'inventory_ip': AccessLevel.write,
}


@pytest.fixture()
def h(client, make_user):
    """Auth headers of a user with Write access to every inventory menu."""
    make_user('invwriter', permissions=ALL_WRITE)
    return auth_headers(client, 'invwriter')[0]


def post(client, h, path, payload, expected=201):
    res = client.post(f'{BASE}{path}', json=payload, headers=h)
    assert res.status_code == expected, res.text
    return res.json()


def setup_catalog(client, h):
    """Create isolated category, model, and two non-stock departments so existing DB records never collide."""
    tag = uuid4().hex[:6]
    cat = post(client, h, '/master/categories', {'name': f'Computer-{tag}'})
    model = post(client, h, '/master/models', {'name': f'Dell-{tag}', 'category_id': cat['id']})
    sales = post(client, h, '/master/departments', {'name': f'Sales-{tag}'})
    hr = post(client, h, '/master/departments', {'name': f'HR-{tag}'})
    return cat, model, sales, hr, tag


def purchase(client, h, model_id, qty, source_name=None):
    payload = {'tx_type': 'purchase', 'model_id': model_id, 'qty': qty}
    if source_name is not None:
        payload['source_name'] = source_name
    return post(client, h, '/baseline/transactions', payload)


# ---------- master data ----------


def test_master_crud_rules(client, h):
    cat, _model, sales, _hr, tag = setup_catalog(client, h)
    assert 'note' not in sales  # departments have no notes
    assert client.post(f'{BASE}/master/departments', json={'name': f" {sales['name'].lower()} "}, headers=h).status_code == 409
    assert client.post(f'{BASE}/master/unknown', json={'name': 'x'}, headers=h).status_code == 404

    # Stock in IT is always present as a system department and cannot be deleted
    depts = client.get(f'{BASE}/master/departments', headers=h).json()
    stock = next(d for d in depts if d['is_stock'])
    assert stock['name'] == 'Stock in IT'
    assert client.delete(f'{BASE}/master/departments/{stock["id"]}', headers=h).status_code == 409

    vlan = post(client, h, '/master/vlans', {'name': f'C-{tag} VLAN 249', 'vlan_no': '249', 'prefix': '10.249.249'})
    assert vlan['sheet_name'] == f'10.249.249.0 - C-{tag}'
    assert client.post(f'{BASE}/master/vlans', json={'name': f'Other-{tag}', 'prefix': '10.249.249'}, headers=h).status_code == 409
    assert client.post(f'{BASE}/master/vlans', json={'name': f'Bad-{tag}', 'prefix': '10.37'}, headers=h).status_code == 400

    assert client.delete(f'{BASE}/master/categories/{cat["id"]}', headers=h).status_code == 409
    spare = post(client, h, '/master/categories', {'name': f'Spare-{tag}'})
    assert client.delete(f'{BASE}/master/categories/{spare["id"]}', headers=h).status_code == 200

    # Config Prefix (2 octets)
    res_pref = client.put(f'{BASE}/vlan-prefix', json={'prefix_base': '192.168'}, headers=h)
    assert res_pref.status_code == 200 and res_pref.json()['prefix_base'] == '192.168'
    assert client.get(f'{BASE}/vlan-prefix', headers=h).json()['prefix_base'] == '192.168'
    assert client.put(f'{BASE}/vlan-prefix', json={'prefix_base': '999.1'}, headers=h).status_code == 400


# ---------- dynamic category fields ----------


def test_dynamic_fields_validation_and_hidden_values(client, h):
    cat, model, sales, _hr, tag = setup_catalog(client, h)
    cid = cat['id']
    cpu = post(client, h, f'/categories/{cid}/fields', {'label': 'CPU', 'field_type': 'text', 'is_required': True})
    ram = post(client, h, f'/categories/{cid}/fields', {'label': 'RAM', 'field_type': 'number', 'unit': 'GB'})
    kind = post(
        client, h, f'/categories/{cid}/fields', {'label': 'Kind', 'field_type': 'select', 'options': ['Desktop', 'Laptop']}
    )
    assert (cpu['key'], ram['key'], kind['key']) == ('cpu', 'ram', 'kind')
    assert client.post(f'{BASE}/categories/{cid}/fields', json={'label': 'cpu'}, headers=h).status_code == 409
    assert client.post(
        f'{BASE}/categories/{cid}/fields', json={'label': 'Pick', 'field_type': 'select'}, headers=h
    ).status_code == 400

    purchase(client, h, model['id'], 3)
    post(client, h, '/baseline/transactions', {'tx_type': 'transfer', 'to_dept_id': sales['id'], 'model_id': model['id'], 'qty': 3})

    assets = client.get(f'{BASE}/assets', params={'department_id': sales['id']}, headers=h).json()
    assert len(assets) == 3
    target = assets[0]

    def save(attrs, expected=200):
        res = client.put(f'{BASE}/assets/{target["id"]}', json={'attributes': attrs}, headers=h)
        assert res.status_code == expected, res.text
        return res.json()

    save({'ram': 16}, expected=400)  # CPU is required
    save({'cpu': f'i5-{tag}', 'unknown': 1}, expected=400)
    save({'cpu': f'i5-{tag}', 'ram': 'abc'}, expected=400)
    save({'cpu': f'i5-{tag}', 'kind': 'Tablet'}, expected=400)
    saved = save({'cpu': f' i5-{tag} ', 'ram': '16', 'kind': 'Laptop'})
    assert saved['attributes'] == {'cpu': f'i5-{tag}', 'ram': 16, 'kind': 'Laptop'}

    # Field with values is only deactivated; saved values remain in JSONB
    res = client.delete(f'{BASE}/categories/{cid}/fields/{ram["id"]}', headers=h)
    assert res.status_code == 200 and 'deactivated' in res.json()['message']
    fields = client.get(f'{BASE}/categories/{cid}/fields', headers=h).json()
    assert next(f for f in fields if f['key'] == 'ram')['is_active'] is False
    again = save({'cpu': f'i7-{tag}'})
    assert again['attributes']['ram'] == 16
    assert save({'cpu': f'i7-{tag}', 'ram': 8}, expected=400)

    unused = post(client, h, f'/categories/{cid}/fields', {'label': 'Colour'})
    res = client.delete(f'{BASE}/categories/{cid}/fields/{unused["id"]}', headers=h)
    assert 'deactivated' not in res.json()['message']

    found = client.get(f'{BASE}/assets', params={'search': f'i7-{tag}'}, headers=h).json()
    assert [a['id'] for a in found] == [target['id']]
    cats = client.get(f'{BASE}/lookups', headers=h).json()['categories']
    assert {f['key'] for c in cats if c['id'] == cid for f in c['fields']} == {'cpu', 'kind'}


def test_dynamic_field_default_values_on_transfer_and_return(client, h):
    cat, model, sales, _hr, tag = setup_catalog(client, h)
    cid = cat['id']

    # Invalid default rejected
    assert (
        client.post(
            f'{BASE}/categories/{cid}/fields',
            json={'label': 'RAM', 'field_type': 'number', 'default_value': 'not-a-num'},
            headers=h,
        ).status_code
        == 400
    )

    post(client, h, f'/categories/{cid}/fields', {'label': 'CPU', 'field_type': 'text', 'default_value': f'i5-{tag}'})
    post(client, h, f'/categories/{cid}/fields', {'label': 'RAM', 'field_type': 'number', 'unit': 'GB', 'default_value': 16})
    post(
        client,
        h,
        f'/categories/{cid}/fields',
        {'label': 'OS', 'field_type': 'select', 'options': ['Win 11', 'Linux'], 'default_value': 'Win 11'},
    )

    purchase(client, h, model['id'], 3)
    post(
        client,
        h,
        '/baseline/transactions',
        {'tx_type': 'transfer', 'to_dept_id': sales['id'], 'model_id': model['id'], 'qty': 2},
    )

    assets = client.get(f'{BASE}/assets', params={'department_id': sales['id']}, headers=h).json()
    assert len(assets) == 2
    for a in assets:
        assert a['attributes'] == {'cpu': f'i5-{tag}', 'ram': 16, 'os': 'Win 11'}

    # Untouched assets holding only defaults can still be returned cleanly
    post(
        client,
        h,
        '/baseline/transactions',
        {'tx_type': 'return', 'from_dept_id': sales['id'], 'model_id': model['id'], 'qty': 1},
    )
    remaining = client.get(f'{BASE}/assets', params={'department_id': sales['id']}, headers=h).json()
    assert len(remaining) == 1

    # Modified dynamic attributes can be saved and protect the asset from silent Return until cleared
    mod = client.put(
        f'{BASE}/assets/{remaining[0]["id"]}',
        json={'attributes': {'cpu': f'i5-{tag}', 'ram': 32, 'os': 'Linux'}},
        headers=h,
    )
    assert mod.status_code == 200 and mod.json()['attributes']['ram'] == 32
    assert (
        client.post(
            f'{BASE}/baseline/transactions',
            json={'tx_type': 'return', 'from_dept_id': sales['id'], 'model_id': model['id'], 'qty': 1},
            headers=h,
        ).status_code
        == 400
    )


# ---------- baseline (Purchase / Transfer / Return) & Asset List sync ----------


def test_baseline_flow_and_no_manual_asset_crud(client, h):
    _cat, model, sales, hr, tag = setup_catalog(client, h)
    mid = model['id']

    # Only purchase, transfer, return are accepted
    for bad_type in ('opening', 'delivery', 'write_off'):
        res = client.post(
            f'{BASE}/baseline/transactions',
            json={'tx_type': bad_type, 'to_dept_id': sales['id'], 'model_id': mid, 'qty': 1},
            headers=h,
        )
        assert res.status_code == 422

    # Assets cannot be created or deleted manually
    assert client.post(f'{BASE}/assets', json={}, headers=h).status_code == 405

    # Purchase goes directly into Stock in IT (does not create Asset List rows yet) and accepts manual From text
    buy = purchase(client, h, mid, 10, source_name=f'PT Vendor {tag}')
    assert buy['to'] == 'Stock in IT' and buy['from'] == f'PT Vendor {tag}' and buy['source_name'] == f'PT Vendor {tag}'
    assert len(client.get(f'{BASE}/baseline/transactions', params={'search': f'Vendor {tag}'}, headers=h).json()) == 1
    assert client.get(f'{BASE}/assets', params={'model_id': mid}, headers=h).json() == []

    # Cannot transfer more than available stock in Stock in IT
    over = client.post(
        f'{BASE}/baseline/transactions',
        json={'tx_type': 'transfer', 'to_dept_id': sales['id'], 'model_id': mid, 'qty': 11},
        headers=h,
    )
    assert over.status_code == 400

    # Transfer from Stock in IT -> Sales creates 4 rows in Asset List
    post(client, h, '/baseline/transactions', {'tx_type': 'transfer', 'to_dept_id': sales['id'], 'model_id': mid, 'qty': 4})
    sales_assets = client.get(f'{BASE}/assets', params={'department_id': sales['id']}, headers=h).json()
    assert len(sales_assets) == 4
    assert client.delete(f'{BASE}/assets/{sales_assets[0]["id"]}', headers=h).status_code == 405

    # Fill in one asset in Sales, then transfer 1 unit from Sales -> HR (moves an empty slot first)
    filled = client.put(f'{BASE}/assets/{sales_assets[0]["id"]}', json={'user_name': 'Alice'}, headers=h).json()
    post(
        client,
        h,
        '/baseline/transactions',
        {'tx_type': 'transfer', 'from_dept_id': sales['id'], 'to_dept_id': hr['id'], 'model_id': mid, 'qty': 1},
    )

    matrix = client.get(f'{BASE}/baseline/matrix', headers=h).json()
    dept_idx = {d['name']: i for i, d in enumerate(matrix['departments'])}
    row = next(r for r in matrix['rows'] if r['model_id'] == mid)
    assert row['name'] == model['name']
    assert row['values'][dept_idx[hr['name']]] == 1
    assert row['values'][dept_idx[sales['name']]] == 3
    assert (row['subtotal'], row['stock'], row['total']) == (4, 6, 10)

    # Direct inter-department transfer even when ALL assets at Sales have filled details (no need to return to IT)
    client.put(f'{BASE}/assets/{sales_assets[1]["id"]}', json={'user_name': 'Bob'}, headers=h)
    client.put(f'{BASE}/assets/{sales_assets[2]["id"]}', json={'user_name': 'Carol'}, headers=h)
    direct = post(
        client,
        h,
        '/baseline/transactions',
        {'tx_type': 'transfer', 'from_dept_id': sales['id'], 'to_dept_id': hr['id'], 'model_id': mid, 'qty': 1},
    )
    assert direct['from'] == sales['name'] and direct['to'] == hr['name']
    hr_assets = client.get(f'{BASE}/assets', params={'department_id': hr['id']}, headers=h).json()
    assert len(hr_assets) == 2

    # Clean up HR and Sales: delete the direct transfer moves an asset back; fill all remaining at Sales before testing Return guard
    assert client.delete(f'{BASE}/baseline/transactions/{direct["id"]}', headers=h).status_code == 200
    sales_after = client.get(f'{BASE}/assets', params={'department_id': sales['id']}, headers=h).json()
    assert len(sales_after) == 3
    for idx, a in enumerate(sales_after):
        client.put(f'{BASE}/assets/{a["id"]}', json={'user_name': f'User-{idx}'}, headers=h)

    # Returning filled assets from Sales -> Stock in IT is blocked until cleared
    blocked = client.post(
        f'{BASE}/baseline/transactions',
        json={'tx_type': 'return', 'from_dept_id': sales['id'], 'model_id': mid, 'qty': 1},
        headers=h,
    )
    assert blocked.status_code == 400 and 'Clear' in blocked.json()['detail']

    # Clear all Sales assets, then Return succeeds and deletes the placeholders
    for a in sales_after:
        client.put(f'{BASE}/assets/{a["id"]}', json={'user_name': ''}, headers=h)
    ret = post(client, h, '/baseline/transactions', {'tx_type': 'return', 'from_dept_id': sales['id'], 'model_id': mid, 'qty': 3})
    assert ret['to'] == 'Stock in IT'
    assert client.get(f'{BASE}/assets', params={'department_id': sales['id']}, headers=h).json() == []


def test_baseline_export_is_xlsx(client, h):
    _cat, model, _sales, _hr, _tag = setup_catalog(client, h)
    purchase(client, h, model['id'], 5)
    res = client.get(f'{BASE}/baseline/export', headers=h)
    assert res.status_code == 200
    assert 'attachment' in res.headers['content-disposition']
    with zipfile.ZipFile(BytesIO(res.content)) as zf:
        sheet1 = zf.read('xl/worksheets/sheet1.xml').decode()
        assert model['name'] in sheet1 and 'Stock in IT' in sheet1 and 'Total Delivered' in sheet1
        assert 'xl/worksheets/sheet2.xml' in zf.namelist()


def test_assets_export_is_xlsx(client, make_user, h):
    cat, model, sales, _hr, tag = setup_catalog(client, h)
    post(client, h, f'/categories/{cat["id"]}/fields', {'label': 'CPU', 'field_type': 'text', 'default_value': f'i5-{tag}'})
    post(client, h, f'/categories/{cat["id"]}/fields', {'label': 'RAM', 'field_type': 'number', 'unit': 'GB', 'default_value': 16})
    purchase(client, h, model['id'], 2)
    post(client, h, '/baseline/transactions', {'tx_type': 'transfer', 'to_dept_id': sales['id'], 'model_id': model['id'], 'qty': 2})

    make_user('assetreader2', permissions={'inventory_assets': AccessLevel.read})
    make_user('noinv2')
    h_read = auth_headers(client, 'assetreader2')[0]
    h_none = auth_headers(client, 'noinv2')[0]

    assert client.get(f'{BASE}/assets/export', headers=h_none).status_code == 403

    # Export all categories: Asset List (with Specs), per-category sheet with dynamic columns, Summary
    res_all = client.get(f'{BASE}/assets/export', headers=h_read)
    assert res_all.status_code == 200
    assert 'attachment' in res_all.headers['content-disposition']
    with zipfile.ZipFile(BytesIO(res_all.content)) as zf:
        wb_xml = zf.read('xl/workbook.xml').decode()
        assert 'Asset List' in wb_xml and cat['name'] in wb_xml and 'Summary' in wb_xml
        sheet1 = zf.read('xl/worksheets/sheet1.xml').decode()
        assert f'i5-{tag}' in sheet1

    # Export filtered by category_id: sheet 1 directly has dynamic headers (CPU, RAM (GB))
    res_cat = client.get(f'{BASE}/assets/export', params={'category_id': cat['id']}, headers=h_read)
    assert res_cat.status_code == 200
    with zipfile.ZipFile(BytesIO(res_cat.content)) as zf:
        sheet1 = zf.read('xl/worksheets/sheet1.xml').decode()
        assert 'RAM (GB)' in sheet1 and f'i5-{tag}' in sheet1


# ---------- baseline attachments ----------


def test_transaction_attachments(client, h, make_user, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'upload_dir', str(tmp_path))
    monkeypatch.setattr(settings, 'max_upload_mb', 1)
    make_user('invreader', permissions={'inventory_baseline': AccessLevel.read})
    h_read = auth_headers(client, 'invreader')[0]

    _cat, model, sales, _hr, _tag = setup_catalog(client, h)
    buy = purchase(client, h, model['id'], 5)
    transfer = post(
        client, h, '/baseline/transactions', {'tx_type': 'transfer', 'to_dept_id': sales['id'], 'model_id': model['id'], 'qty': 1}
    )
    assert buy['supports_files'] is True and transfer['supports_files'] is True

    url = f'{BASE}/baseline/transactions/{buy["id"]}/files'
    files = [('files', ('invoice.pdf', b'%PDF', 'application/pdf')), ('files', ('tool.exe', b'MZ', 'application/x-msdownload'))]
    assert client.post(url, files=files, headers=h_read).status_code == 403
    res = client.post(url, files=files, headers=h)
    assert res.status_code == 201, res.text
    uploaded = res.json()
    assert {f['original_name'] for f in uploaded} == {'invoice.pdf', 'tool.exe'}

    big = client.post(url, files=[('files', ('big.bin', b'x' * (1024 * 1024 + 5), 'application/octet-stream'))], headers=h)
    assert big.status_code == 413

    txs = client.get(f'{BASE}/baseline/transactions', headers=h_read).json()
    assert len(next(t for t in txs if t['id'] == buy['id'])['files']) == 2
    dl = client.get(f'{url}/{uploaded[0]["id"]}/download', headers=h_read)
    assert dl.status_code == 200 and 'attachment' in dl.headers['content-disposition']
    assert client.delete(f'{url}/{uploaded[0]["id"]}', headers=h_read).status_code == 403

    folder = tmp_path / 'inventory' / 'transactions' / str(buy['id'])
    assert folder.exists()
    assert client.delete(f'{BASE}/baseline/transactions/{transfer["id"]}', headers=h).status_code == 200
    assert client.delete(f'{BASE}/baseline/transactions/{buy["id"]}', headers=h).status_code == 200
    assert not folder.exists()


# ---------- IP usage ----------


def test_ip_usage_duplicates_and_validation(client, h):
    _cat, model, sales, _hr, tag = setup_catalog(client, h)
    prefix = '10.251.251'
    vlan_res = post(client, h, '/master/vlans', {'name': f'TestVLAN-{tag}', 'vlan_no': '251', 'prefix': prefix})
    purchase(client, h, model['id'], 2)
    post(client, h, '/baseline/transactions', {'tx_type': 'transfer', 'to_dept_id': sales['id'], 'model_id': model['id'], 'qty': 2})
    asset = client.get(f'{BASE}/assets', params={'department_id': sales['id']}, headers=h).json()[0]

    def save(ip, expected=200):
        res = client.put(f'{BASE}/assets/{asset["id"]}', json={'ip_address': ip}, headers=h)
        assert res.status_code == expected, res.text

    save(f'{prefix}.5')
    save(f'{prefix}.300', expected=400)

    entry = post(client, h, '/ip/entries', {'ip': f'{prefix}.9', 'description': 'Printer', 'ip_type': 'Printer'})
    assert client.post(f'{BASE}/ip/entries', json={'ip': f'{prefix}.9'}, headers=h).status_code == 409
    assert client.post(f'{BASE}/ip/entries', json={'ip': f'{prefix}.0'}, headers=h).status_code == 400

    post(client, h, '/ip/entries', {'ip': f'{prefix}.5', 'description': 'Oops'})
    overview = client.get(f'{BASE}/ip/overview', headers=h).json()
    subnet = next(s for s in overview['subnets'] if s['prefix'] == prefix)
    assert (subnet['used'], subnet['assets'], subnet['manual'], subnet['conflicts'], subnet['free']) == (2, 1, 1, 1, 252)

    rows = client.get(f'{BASE}/ip/subnet/{prefix}', headers=h).json()
    assert len(rows) == 254
    five = next(r for r in rows if r['ip'] == f'{prefix}.5')
    assert five['conflict'] is True and sorted(five['sources']) == ['Asset', 'Manual']
    assert next(r for r in rows if r['ip'] == f'{prefix}.9')['entry_id'] == entry['id']

    vlans = client.get(f'{BASE}/master/vlans', headers=h).json()
    vlan = next(v for v in vlans if v['id'] == vlan_res['id'])
    assert vlan['ip_total'] == 2 and vlan['ip_free'] == 252

    # Bulk Reserve IP range (10.251.251.5..10.251.251.10 -> .5 & .9 already used -> 4 created, 2 skipped)
    assert (
        client.post(
            f'{BASE}/ip/entries/bulk',
            json={'start_ip': f'{prefix}.5', 'end_ip': f'{prefix}.10', 'skip_existing': False},
            headers=h,
        ).status_code
        == 409
    )
    assert (
        client.post(
            f'{BASE}/ip/entries/bulk',
            json={'start_ip': f'{prefix}.10', 'end_ip': f'{prefix}.5'},
            headers=h,
        ).status_code
        == 400
    )
    assert (
        client.post(
            f'{BASE}/ip/entries/bulk',
            json={'start_ip': f'{prefix}.10', 'end_ip': '10.252.252.12'},
            headers=h,
        ).status_code
        == 400
    )
    bulk = post(
        client,
        h,
        '/ip/entries/bulk',
        {
            'start_ip': f'{prefix}.5',
            'end_ip': f'{prefix}.10',
            'skip_existing': True,
            'ip_type': 'Printer',
            'description': 'Reserved pool',
        },
    )
    assert bulk['created'] == 4 and bulk['skipped'] == 2
    assert set(bulk['ips']) == {f'{prefix}.6', f'{prefix}.7', f'{prefix}.8', f'{prefix}.10'}

    # Export Excel IP Usage (single subnet + all subnets)
    res_sub = client.get(f'{BASE}/ip/export', params={'prefix': prefix}, headers=h)
    assert res_sub.status_code == 200 and 'attachment' in res_sub.headers['content-disposition']
    with zipfile.ZipFile(BytesIO(res_sub.content)) as zf:
        wb_xml = zf.read('xl/workbook.xml').decode()
        assert f'{prefix}.0 - TestVLAN-{tag}' in wb_xml
        sheet1 = zf.read('xl/worksheets/sheet1.xml').decode()
        assert f'{prefix}.1' in sheet1 and f'{prefix}.254' in sheet1 and 'Reserved pool' in sheet1

    res_all = client.get(f'{BASE}/ip/export', headers=h)
    assert res_all.status_code == 200
    with zipfile.ZipFile(BytesIO(res_all.content)) as zf:
        assert 'Summary' in zf.read('xl/workbook.xml').decode()


# ---------- permissions ----------


def test_inventory_permissions(client, make_user, h):
    make_user('nobody')
    make_user('assetreader', permissions={'inventory_assets': AccessLevel.read})
    h_none = auth_headers(client, 'nobody')[0]
    h_read = auth_headers(client, 'assetreader')[0]

    assert client.get(f'{BASE}/lookups', headers=h_none).status_code == 403
    assert client.get(f'{BASE}/assets', headers=h_none).status_code == 403

    assert client.get(f'{BASE}/assets', headers=h_read).status_code == 200
    assert client.get(f'{BASE}/lookups', headers=h_read).status_code == 200
    assert client.put(f'{BASE}/assets/999', json={}, headers=h_read).status_code == 403
    assert client.get(f'{BASE}/master/departments', headers=h_read).status_code == 403
    assert client.get(f'{BASE}/baseline/matrix', headers=h_read).status_code == 403
    assert client.get(f'{BASE}/ip/overview', headers=h_read).status_code == 403
    assert client.post(f'{BASE}/master/departments', json={'name': 'X'}, headers=h_read).status_code == 403
