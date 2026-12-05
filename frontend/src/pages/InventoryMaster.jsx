import { useCallback, useEffect, useMemo, useState } from 'react'
import { createMaster, fetchMaster, fetchVlanPrefix, removeMaster, saveVlanPrefix, updateMaster } from '../api/inventory'
import ConfirmDialog from '../components/ConfirmDialog'
import Icon from '../components/Icon'
import Modal from '../components/Modal'
import CategoryFieldsModal from '../components/inventory/CategoryFieldsModal'
import { SortTh, useSort } from '../components/inventory/SortableTable'
import { READ_ONLY_TITLE } from '../data/inventoryConfig'
import { useApp } from '../store/AppContext'

const TABS = [
  { key: 'departments', label: 'Departments', singular: 'Department', icon: 'building' },
  { key: 'categories', label: 'Categories', singular: 'Category', icon: 'layers' },
  { key: 'models', label: 'Models', singular: 'Model', icon: 'package' },
  { key: 'vlans', label: 'VLAN', singular: 'VLAN', icon: 'globe' },
]

function VlanPrefixModal({ currentBase, onClose, onSaved }) {
  const { toast } = useApp()
  const [prefixBase, setPrefixBase] = useState(currentBase || '10.37')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (saving) return
    const cleaned = prefixBase.trim()
    if (!/^\d{1,3}\.\d{1,3}$/.test(cleaned)) {
      return setError('Prefix base must be 2 octets, e.g. 10.37 or 192.168.')
    }
    setSaving(true)
    setError('')
    const res = await saveVlanPrefix(cleaned)
    setSaving(false)
    if (!res.ok) return setError(res.error)
    toast(`Default VLAN prefix saved (${res.data.prefix_base}).`)
    onSaved(res.data.prefix_base)
    onClose()
  }

  return (
    <Modal
      title="Config Prefix"
      subtitle="Default first 2 octets used to auto-fill Prefix when typing VLAN No."
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose} disabled={saving}>
            Cancel
          </button>
          <button className="btn btn-primary" type="submit" form="vlan-prefix-form" disabled={saving}>
            {saving ? 'Saving...' : 'Save'}
          </button>
        </>
      }
    >
      <form id="vlan-prefix-form" onSubmit={handleSubmit} noValidate>
        {error && (
          <div className="notice error" role="alert">
            <Icon name="alert" /> {error}
          </div>
        )}
        <div className="field">
          <label htmlFor="cfg-prefix-base">Prefix Base (2 octets) *</label>
          <input
            id="cfg-prefix-base"
            className="input"
            placeholder="e.g. 10.37 or 192.168"
            value={prefixBase}
            onChange={(e) => setPrefixBase(e.target.value)}
            autoFocus
            maxLength={15}
          />
          <span className="hint">
            Auto-fill preview: <strong>{prefixBase.trim() || '10.37'}.&lt;VLAN No.&gt;</strong>
          </span>
        </div>
      </form>
    </Modal>
  )
}

function MasterFormModal({ kind, item, categories, ipBase, onClose, onSaved }) {
  const { toast } = useApp()
  const isEdit = Boolean(item)
  const tabMeta = TABS.find((t) => t.key === kind)

  const [form, setForm] = useState({
    name: item?.name || '',
    categoryId: item?.category_id ? String(item.category_id) : '',
    vlanNo: item?.vlan_no || '',
    prefix: item?.prefix || '',
    note: item?.note || '',
  })
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const handleVlanNoChange = (val) => {
    const trimmed = val.trim()
    setForm((prev) => ({
      ...prev,
      vlanNo: val,
      prefix: /^\d{1,3}$/.test(trimmed) ? `${ipBase}.${trimmed}` : '',
    }))
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (saving) return
    if (!form.name.trim()) return setError('Name is required.')

    const body = { name: form.name.trim() }
    if (kind === 'models') {
      body.category_id = form.categoryId ? Number(form.categoryId) : null
    } else if (kind === 'vlans') {
      body.vlan_no = form.vlanNo.trim() || null
      body.prefix = form.prefix.trim() || null
      body.note = form.note.trim() || null
    }

    setSaving(true)
    const res = isEdit ? await updateMaster(kind, item.id, body) : await createMaster(kind, body)
    setSaving(false)
    if (!res.ok) return setError(res.error)

    toast(isEdit ? `${tabMeta.singular} updated.` : `${tabMeta.singular} added.`)
    onSaved()
    onClose()
  }

  return (
    <Modal
      title={`${isEdit ? 'Edit' : 'Add'} ${tabMeta.singular}`}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose} disabled={saving}>
            Cancel
          </button>
          <button className="btn btn-primary" type="submit" form="master-form" disabled={saving}>
            {saving ? 'Saving...' : 'Save'}
          </button>
        </>
      }
    >
      <form id="master-form" onSubmit={handleSubmit} noValidate>
        {error && (
          <div className="notice error" role="alert">
            <Icon name="alert" /> {error}
          </div>
        )}
        <div className="field">
          <label htmlFor="m-name">Name *</label>
          <input
            id="m-name"
            className="input"
            value={form.name}
            onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))}
            autoFocus
            maxLength={240}
          />
        </div>

        {kind === 'models' && (
          <div className="field">
            <label htmlFor="m-cat">Category</label>
            <select
              id="m-cat"
              className="select"
              value={form.categoryId}
              onChange={(e) => setForm((p) => ({ ...p, categoryId: e.target.value }))}
            >
              <option value="">— Uncategorized —</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
        )}

        {kind === 'vlans' && (
          <>
            <div className="form-row">
              <div className="field">
                <label htmlFor="m-vlan-no">VLAN No.</label>
                <input
                  id="m-vlan-no"
                  className="input"
                  value={form.vlanNo}
                  onChange={(e) => handleVlanNoChange(e.target.value)}
                  maxLength={20}
                />
              </div>
              <div className="field">
                <label htmlFor="m-prefix">Prefix (3 octets)</label>
                <input
                  id="m-prefix"
                  className="input"
                  placeholder={`${ipBase}.21`}
                  value={form.prefix}
                  disabled
                  maxLength={20}
                />
                <span className="hint">
                  Auto-filled from Config Prefix ({ipBase}.&lt;VLAN No.&gt;). Leave VLAN No. blank if no IP subnet.
                </span>
              </div>
            </div>
            <div className="field">
              <label htmlFor="m-note">Notes</label>
              <textarea
                id="m-note"
                className="input"
                rows={2}
                value={form.note}
                onChange={(e) => setForm((p) => ({ ...p, note: e.target.value }))}
              />
            </div>
          </>
        )}
      </form>
    </Modal>
  )
}

export default function InventoryMaster() {
  const { can, toast, inventoryVersion } = useApp()
  const canWrite = can('inventory_master', 'write')

  const [tab, setTab] = useState('departments')
  const [data, setData] = useState({ departments: [], categories: [], models: [], vlans: [] })
  const [ipBase, setIpBase] = useState('10.37')
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [search, setSearch] = useState('')
  const [dialog, setDialog] = useState(null)

  const loadAll = useCallback(async () => {
    const [dRes, cRes, mRes, vRes, pRes] = await Promise.all([
      fetchMaster('departments'),
      fetchMaster('categories'),
      fetchMaster('models'),
      fetchMaster('vlans'),
      fetchVlanPrefix(),
    ])
    const firstErr = [dRes, cRes, mRes, vRes].find((r) => !r.ok)
    if (firstErr) {
      setLoadError(firstErr.error)
    } else {
      setLoadError('')
      setData({
        departments: dRes.items,
        categories: cRes.items,
        models: mRes.items,
        vlans: vRes.items,
      })
      if (pRes.ok) setIpBase(pRes.prefixBase)
    }
    setLoading(false)
  }, [])

  useEffect(() => {
    loadAll()
  }, [loadAll, inventoryVersion])

  const tabMeta = TABS.find((t) => t.key === tab)

  const columns = useMemo(() => {
    if (tab === 'departments') {
      return [
        { key: 'name', label: 'Name' },
        { key: 'used', label: 'Used', type: 'num', cls: 'inv-num' },
      ]
    }
    if (tab === 'categories') {
      return [
        { key: 'name', label: 'Name' },
        { key: 'field_count', label: 'Dynamic Fields', type: 'num', cls: 'inv-num' },
        { key: 'used', label: 'Model Count', type: 'num', cls: 'inv-num' },
      ]
    }
    if (tab === 'models') {
      return [
        { key: 'name', label: 'Name' },
        { key: 'category', label: 'Category' },
        { key: 'used', label: 'Used', type: 'num', cls: 'inv-num' },
      ]
    }
    return [
      { key: 'name', label: 'Name' },
      { key: 'vlan_no', label: 'VLAN No.', type: 'num' },
      { key: 'prefix', label: 'Prefix' },
      { key: 'note', label: 'Notes' },
      { key: 'ip_assets', label: 'IP Used', type: 'num', cls: 'inv-num' },
      { key: 'ip_manual', label: 'Manual IP', type: 'num', cls: 'inv-num' },
      { key: 'ip_total', label: 'Total Used', type: 'num', cls: 'inv-num' },
      { key: 'ip_free', label: 'Free IP', type: 'num', cls: 'inv-num' },
    ]
  }, [tab])

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase()
    const list = data[tab] || []
    if (!q) return list
    return list.filter((row) =>
      [row.name, row.category, row.vlan_no, row.prefix, row.note].some((v) =>
        String(v || '')
          .toLowerCase()
          .includes(q),
      ),
    )
  }, [data, tab, search])

  const { sort, toggle, sorted } = useSort(filteredRows, columns, 'name')

  const askDelete = (item) => {
    setDialog({
      type: 'confirm',
      title: `Delete ${tabMeta.singular}?`,
      message: `Delete "${item.name}"? Records still referenced by assets or transactions cannot be deleted.`,
      confirmLabel: 'Delete',
      danger: true,
      onConfirm: async () => {
        const res = await removeMaster(tab, item.id)
        if (!res.ok) {
          toast(res.error, 'error')
          return
        }
        toast(`${tabMeta.singular} deleted.`)
        loadAll()
      },
    })
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Master Data</h1>
          <p>Manage departments, categories with dynamic asset fields, models, and VLAN IP subnets.</p>
        </div>
        <div className="page-actions">
          {tab === 'vlans' && (
            <button
              className="btn"
              disabled={!canWrite}
              title={canWrite ? `Current auto-fill prefix: ${ipBase}.x` : READ_ONLY_TITLE}
              onClick={() => setDialog({ type: 'prefix' })}
            >
              <Icon name="settings" /> Config Prefix
            </button>
          )}
          <button
            className="btn btn-primary"
            disabled={!canWrite}
            title={canWrite ? '' : READ_ONLY_TITLE}
            onClick={() => setDialog({ type: 'form', item: null })}
          >
            <Icon name="plus" /> Add {tabMeta.singular}
          </button>
        </div>
      </div>

      {!canWrite && (
        <div className="notice warn">
          <Icon name="info" />
          <span>Your access level for Master Data is Read, so changes are disabled.</span>
        </div>
      )}
      {loadError && (
        <div className="notice error" role="alert">
          <Icon name="alert" /> {loadError}
        </div>
      )}

      <div className="ad-tabs" role="tablist" aria-label="Master Data categories">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={tab === t.key}
            className={`ad-tab ${tab === t.key ? 'active' : ''}`}
            onClick={() => {
              setTab(t.key)
              setSearch('')
            }}
          >
            <Icon name={t.icon} />
            <span>{t.label}</span>
            <span className="inv-tab-count">{data[t.key].length}</span>
          </button>
        ))}
      </div>

      <section className="card" style={{ overflow: 'hidden' }}>
        <div className="toolbar">
          <div className="input-icon">
            <Icon name="search" />
            <input
              className="input"
              placeholder={`Search ${tabMeta.label.toLowerCase()}...`}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              aria-label={`Search ${tabMeta.label}`}
            />
          </div>
          <span className="count">{sorted.length} records</span>
        </div>

        {loading ? (
          <div className="empty">
            <p>Loading master data...</p>
          </div>
        ) : sorted.length === 0 ? (
          <div className="empty">
            <Icon name={tabMeta.icon} />
            <p>No {tabMeta.label.toLowerCase()} found.</p>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  {columns.map((c) => (
                    <SortTh key={c.key} col={c} sort={sort} onSort={toggle} />
                  ))}
                  <th style={{ textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {sorted.map((x) => (
                  <tr key={x.id}>
                    <td className="cell-main" data-label="Name">
                      <strong>{x.name}</strong>
                      {x.is_stock && (
                        <span className="badge badge-teal" style={{ marginLeft: 8 }}>
                          System Stock
                        </span>
                      )}
                    </td>

                    {tab === 'departments' && (
                      <td className="inv-num" data-label="Used">
                        {x.used}
                      </td>
                    )}

                    {tab === 'categories' && (
                      <>
                        <td className="inv-num" data-label="Dynamic Fields">
                          <span className="badge badge-blue">{x.field_count} fields</span>
                        </td>
                        <td className="inv-num" data-label="Model Count">
                          {x.used}
                        </td>
                      </>
                    )}

                    {tab === 'models' && (
                      <>
                        <td data-label="Category">{x.category || <span className="hint">—</span>}</td>
                        <td className="inv-num" data-label="Used">
                          {x.used}
                        </td>
                      </>
                    )}

                    {tab === 'vlans' && (
                      <>
                        <td data-label="VLAN No.">{x.vlan_no || '—'}</td>
                        <td data-label="Prefix">{x.prefix ? `${x.prefix}.0/24` : '—'}</td>
                        <td data-label="Notes">{x.note || '—'}</td>
                        {x.ip_total === null || x.ip_total === undefined ? (
                          <td className="inv-num" colSpan={4} data-label="IP Subnet">
                            <span className="hint">— no IP subnet —</span>
                          </td>
                        ) : (
                          <>
                            <td className="inv-num" data-label="IP Used">
                              {x.ip_assets}
                            </td>
                            <td className="inv-num" data-label="Manual IP">
                              {x.ip_manual}
                            </td>
                            <td className="inv-num" data-label="Total Used">
                              <strong>{x.ip_total}</strong>
                            </td>
                            <td className="inv-num" data-label="Free IP">
                              <strong style={x.ip_free <= 25 ? { color: 'var(--danger)' } : undefined}>
                                {x.ip_free}
                              </strong>
                            </td>
                          </>
                        )}
                      </>
                    )}

                    <td className="cell-actions" data-label="Actions">
                      <div className="row-actions">
                        {tab === 'categories' && (
                          <button
                            className="btn btn-sm"
                            onClick={() => setDialog({ type: 'fields', category: x })}
                            title="Configure dynamic fields for this category"
                          >
                            <Icon name="sliders" /> Fields
                          </button>
                        )}
                        {canWrite && (
                          <button
                            className="btn-icon"
                            title={`Edit ${tabMeta.singular}`}
                            aria-label={`Edit ${x.name}`}
                            onClick={() => setDialog({ type: 'form', item: x })}
                          >
                            <Icon name="edit" />
                          </button>
                        )}
                        {canWrite && (
                          <button
                            className="btn-icon danger"
                            title={x.is_stock ? 'System stock cannot be deleted' : `Delete ${tabMeta.singular}`}
                            aria-label={`Delete ${x.name}`}
                            disabled={Boolean(x.is_stock)}
                            onClick={() => askDelete(x)}
                          >
                            <Icon name="trash" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {dialog?.type === 'prefix' && (
        <VlanPrefixModal
          currentBase={ipBase}
          onClose={() => setDialog(null)}
          onSaved={(nextBase) => setIpBase(nextBase)}
        />
      )}

      {dialog?.type === 'form' && (
        <MasterFormModal
          kind={tab}
          item={dialog.item}
          categories={data.categories}
          ipBase={ipBase}
          onClose={() => setDialog(null)}
          onSaved={loadAll}
        />
      )}

      {dialog?.type === 'fields' && (
        <CategoryFieldsModal
          category={dialog.category}
          canWrite={canWrite}
          onClose={() => setDialog(null)}
          onChanged={loadAll}
        />
      )}

      {dialog?.type === 'confirm' && <ConfirmDialog {...dialog} onClose={() => setDialog(null)} />}
    </>
  )
}
