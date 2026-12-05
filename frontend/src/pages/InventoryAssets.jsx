import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { exportAssetsExcel, fetchAssets, fetchLookups, updateAsset } from '../api/inventory'
import Icon from '../components/Icon'
import Modal from '../components/Modal'
import DynamicFields from '../components/inventory/DynamicFields'
import { SortTh, useSort } from '../components/inventory/SortableTable'
import { formatFieldValue } from '../data/inventoryConfig'
import { useApp } from '../store/AppContext'

function AssetFormModal({ editing, lookups, canWrite, onClose, onSaved }) {
  const { toast } = useApp()

  const [form, setForm] = useState({
    assetCode: editing.asset_code || '',
    area: editing.area || '',
    vlanId: editing.vlan_id ? String(editing.vlan_id) : '',
    userName: editing.user_name || '',
    adUser: editing.ad_user || '',
    ipAddress: editing.ip_address || '',
    attributes: editing.attributes ? { ...editing.attributes } : {},
  })
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const categoryFields = useMemo(() => {
    if (!editing.category_id) return []
    const cat = lookups.categories.find((c) => c.id === editing.category_id)
    return cat?.fields || []
  }, [lookups.categories, editing.category_id])

  const handleClearDetails = () => {
    setForm((p) => ({
      ...p,
      area: '',
      vlanId: '',
      userName: '',
      adUser: '',
      ipAddress: '',
      attributes: {},
    }))
    setError('')
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!canWrite || saving) return

    for (const f of categoryFields) {
      const val = form.attributes?.[f.key]
      if (f.is_required && (val === undefined || val === null || String(val).trim() === '')) {
        return setError(`'${f.label}' is required for category ${editing.category}.`)
      }
    }

    const cleanAttributes = {}
    for (const f of categoryFields) {
      if (f.key in (form.attributes || {})) {
        cleanAttributes[f.key] = form.attributes[f.key]
      }
    }

    setSaving(true)
    setError('')
    const res = await updateAsset(editing.id, { ...form, attributes: cleanAttributes })
    setSaving(false)
    if (!res.ok) return setError(res.error)

    toast('Asset updated.')
    onSaved()
    onClose()
  }

  return (
    <Modal
      title={canWrite ? `Edit Asset · ${editing.asset_code}` : `Asset Details · ${editing.asset_code}`}
      subtitle={[editing.department, editing.model, editing.category].filter(Boolean).join(' · ')}
      wide
      onClose={onClose}
      footer={
        !canWrite ? (
          <button className="btn" onClick={onClose}>
            Close
          </button>
        ) : (
          <>
            <button type="button" className="btn" onClick={handleClearDetails} disabled={saving} style={{ marginRight: 'auto' }}>
              Clear Details
            </button>
            <button className="btn" type="button" onClick={onClose} disabled={saving}>
              Cancel
            </button>
            <button className="btn btn-primary" type="submit" form="asset-form" disabled={saving}>
              {saving ? 'Saving...' : 'Save'}
            </button>
          </>
        )
      }
    >
      <form id="asset-form" onSubmit={handleSubmit} noValidate>
        {error && (
          <div className="notice error" role="alert">
            <Icon name="alert" /> {error}
          </div>
        )}

        <div className="form-row">
          <div className="field">
            <label htmlFor="a-dept">Department</label>
            <input id="a-dept" className="input" value={editing.department || '—'} disabled />
            <span className="hint">Managed via Asset Baseline (Transfer / Return).</span>
          </div>
          <div className="field">
            <label htmlFor="a-model">Model</label>
            <input
              id="a-model"
              className="input"
              value={editing.model ? `${editing.model}${editing.category ? ` (${editing.category})` : ''}` : '—'}
              disabled
            />
          </div>
        </div>

        <div className="form-row">
          <div className="field">
            <label htmlFor="a-code">Asset Code</label>
            <input
              id="a-code"
              className="input"
              value={form.assetCode}
              disabled={!canWrite}
              onChange={(e) => setForm((p) => ({ ...p, assetCode: e.target.value }))}
              maxLength={40}
            />
          </div>
          <div className="field">
            <label htmlFor="a-area">Area</label>
            <input
              id="a-area"
              className="input"
              placeholder="Building / Floor / Room"
              value={form.area}
              disabled={!canWrite}
              onChange={(e) => setForm((p) => ({ ...p, area: e.target.value }))}
              maxLength={120}
            />
          </div>
        </div>

        <div className="form-row">
          <div className="field">
            <label htmlFor="a-vlan">VLAN</label>
            <select
              id="a-vlan"
              className="select"
              value={form.vlanId}
              disabled={!canWrite}
              onChange={(e) => setForm((p) => ({ ...p, vlanId: e.target.value }))}
            >
              <option value="">— No VLAN —</option>
              {lookups.vlans.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name} {v.prefix ? `(${v.prefix}.0/24)` : ''}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="a-ip">IP Address</label>
            <input
              id="a-ip"
              className="input"
              placeholder="e.g. 10.37.16.25"
              value={form.ipAddress}
              disabled={!canWrite}
              onChange={(e) => setForm((p) => ({ ...p, ipAddress: e.target.value }))}
              maxLength={20}
            />
          </div>
        </div>

        <div className="form-row">
          <div className="field">
            <label htmlFor="a-user">User</label>
            <input
              id="a-user"
              className="input"
              value={form.userName}
              disabled={!canWrite}
              onChange={(e) => setForm((p) => ({ ...p, userName: e.target.value }))}
              maxLength={160}
            />
          </div>
          <div className="field">
            <label htmlFor="a-ad">AD User</label>
            <input
              id="a-ad"
              className="input"
              value={form.adUser}
              disabled={!canWrite}
              onChange={(e) => setForm((p) => ({ ...p, adUser: e.target.value }))}
              maxLength={160}
            />
          </div>
        </div>

        <DynamicFields
          fields={categoryFields}
          values={form.attributes}
          disabled={!canWrite}
          onChange={(attrs) => setForm((p) => ({ ...p, attributes: attrs }))}
        />
      </form>
    </Modal>
  )
}

export default function InventoryAssets() {
  const [searchParams] = useSearchParams()
  const { can, toast, inventoryVersion } = useApp()
  const canWrite = can('inventory_assets', 'write')

  const [lookups, setLookups] = useState({ departments: [], categories: [], models: [], vlans: [] })
  const [assets, setAssets] = useState([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [editing, setEditing] = useState(null)
  const [exporting, setExporting] = useState(false)

  const [filters, setFilters] = useState({
    search: searchParams.get('search') || '',
    categoryId: '',
    modelId: '',
    departmentId: '',
    vlanId: '',
  })

  const loadAll = useCallback(async () => {
    const [lkRes, aRes] = await Promise.all([fetchLookups(), fetchAssets(filters)])
    const err = [lkRes, aRes].find((r) => !r.ok)
    if (err) {
      setLoadError(err.error)
    } else {
      setLoadError('')
      setLookups(lkRes.data)
      setAssets(aRes.items)
    }
    setLoading(false)
  }, [filters])

  useEffect(() => {
    loadAll()
  }, [loadAll, inventoryVersion])

  const fieldsByCatId = useMemo(() => {
    const map = new Map()
    for (const c of lookups.categories) map.set(c.id, c.fields || [])
    return map
  }, [lookups.categories])

  const activeCategoryFields = useMemo(() => {
    if (!filters.categoryId || filters.categoryId === '0') return null
    return fieldsByCatId.get(Number(filters.categoryId)) || []
  }, [filters.categoryId, fieldsByCatId])

  const columns = useMemo(() => {
    const base = [
      { key: 'asset_code', label: 'Code' },
      { key: 'area', label: 'Area' },
      { key: 'department', label: 'Department' },
      { key: 'vlan', label: 'VLAN' },
      { key: 'model', label: 'Model' },
      { key: 'user_name', label: 'User' },
      { key: 'ad_user', label: 'AD User' },
      { key: 'ip_address', label: 'IP Address', type: 'ip' },
    ]
    if (activeCategoryFields) {
      for (const f of activeCategoryFields) {
        base.push({
          key: `attr:${f.key}`,
          label: f.unit ? `${f.label} (${f.unit})` : f.label,
          type: f.field_type === 'number' ? 'num' : undefined,
          val: (r) => r.attributes?.[f.key] ?? '',
        })
      }
    }
    return base
  }, [activeCategoryFields])

  const { sort, toggle, sorted } = useSort(assets, columns, 'asset_code')

  const handleExport = async () => {
    if (exporting) return
    setExporting(true)
    const res = await exportAssetsExcel(filters)
    setExporting(false)
    if (!res.ok) toast(res.error, 'error')
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Asset List</h1>
          <p>Automatically populated from Asset Baseline transfers. Edit each unit to fill user, IP, and category specs.</p>
        </div>
        <div className="page-actions">
          <button className="btn" onClick={handleExport} disabled={exporting || loading}>
            <Icon name="download" /> {exporting ? 'Exporting...' : 'Export Excel'}
          </button>
        </div>
      </div>

      {!canWrite && (
        <div className="notice warn">
          <Icon name="info" />
          <span>Your access level for Asset List is Read, so editing is disabled.</span>
        </div>
      )}
      {loadError && (
        <div className="notice error" role="alert">
          <Icon name="alert" /> {loadError}
        </div>
      )}

      <section className="card" style={{ overflow: 'hidden' }}>
        <div className="toolbar">
          <div className="input-icon">
            <Icon name="search" />
            <input
              className="input"
              placeholder="Search code, user, AD user, IP, or specs..."
              value={filters.search}
              onChange={(e) => setFilters((p) => ({ ...p, search: e.target.value }))}
              aria-label="Search assets"
            />
          </div>
          <select
            className="select"
            value={filters.categoryId}
            onChange={(e) => setFilters((p) => ({ ...p, categoryId: e.target.value }))}
            aria-label="Filter category"
          >
            <option value="">All categories</option>
            {lookups.categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <select
            className="select"
            value={filters.departmentId}
            onChange={(e) => setFilters((p) => ({ ...p, departmentId: e.target.value }))}
            aria-label="Filter department"
          >
            <option value="">All departments</option>
            {lookups.departments
              .filter((d) => !d.is_stock)
              .map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
          </select>
          <select
            className="select"
            value={filters.modelId}
            onChange={(e) => setFilters((p) => ({ ...p, modelId: e.target.value }))}
            aria-label="Filter model"
          >
            <option value="">All models</option>
            {lookups.models.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
          </select>
          <select
            className="select"
            value={filters.vlanId}
            onChange={(e) => setFilters((p) => ({ ...p, vlanId: e.target.value }))}
            aria-label="Filter VLAN"
          >
            <option value="">All VLANs</option>
            {lookups.vlans.map((v) => (
              <option key={v.id} value={v.id}>
                {v.name}
              </option>
            ))}
          </select>
          <span className="count">{sorted.length} assets</span>
        </div>

        {loading ? (
          <div className="empty">
            <p>Loading assets...</p>
          </div>
        ) : sorted.length === 0 ? (
          <div className="empty">
            <Icon name="package" />
            <p>No assets found. Record a Transfer to a department in Asset Baseline to create assets here.</p>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  {columns.map((c) => (
                    <SortTh key={c.key} col={c} sort={sort} onSort={toggle} />
                  ))}
                  {!activeCategoryFields && <th>Specs</th>}
                  <th style={{ textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {sorted.map((a) => {
                  const catFields = a.category_id ? fieldsByCatId.get(a.category_id) || [] : []
                  return (
                    <tr key={a.id}>
                      <td className="cell-main" data-label="Code">
                        <strong>{a.asset_code}</strong>
                        {a.category && <small className="cell-note">{a.category}</small>}
                      </td>
                      <td data-label="Area">{a.area || '—'}</td>
                      <td data-label="Department">{a.department || '—'}</td>
                      <td data-label="VLAN">{a.vlan || '—'}</td>
                      <td data-label="Model">{a.model || '—'}</td>
                      <td data-label="User">{a.user_name || '—'}</td>
                      <td data-label="AD User">{a.ad_user || '—'}</td>
                      <td data-label="IP Address">{a.ip_address ? <code>{a.ip_address}</code> : '—'}</td>

                      {activeCategoryFields ? (
                        activeCategoryFields.map((f) => (
                          <td key={f.key} data-label={f.label}>
                            {formatFieldValue(f, a.attributes?.[f.key]) || '—'}
                          </td>
                        ))
                      ) : (
                        <td data-label="Specs">
                          <div className="inv-specs">
                            {catFields
                              .filter((f) => a.attributes?.[f.key] !== undefined && a.attributes?.[f.key] !== '')
                              .map((f) => (
                                <span key={f.key} className="inv-spec-pill">
                                  <small>{f.label}:</small>
                                  <span>{formatFieldValue(f, a.attributes[f.key])}</span>
                                </span>
                              ))}
                            {catFields.every(
                              (f) => a.attributes?.[f.key] === undefined || a.attributes?.[f.key] === '',
                            ) && <span className="hint">—</span>}
                          </div>
                        </td>
                      )}

                      <td className="cell-actions" data-label="Actions">
                        <div className="row-actions">
                          <button
                            className="btn-icon"
                            title={canWrite ? 'Edit asset' : 'View asset'}
                            aria-label={`Edit ${a.asset_code}`}
                            onClick={() => setEditing(a)}
                          >
                            <Icon name={canWrite ? 'edit' : 'eye'} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {editing && (
        <AssetFormModal
          editing={editing}
          lookups={lookups}
          canWrite={canWrite}
          onClose={() => setEditing(null)}
          onSaved={loadAll}
        />
      )}
    </>
  )
}
