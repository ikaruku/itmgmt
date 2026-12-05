import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  bulkReserveIpEntries,
  createIpEntry,
  exportIpExcel,
  fetchIpEntry,
  fetchIpOverview,
  fetchIpSubnet,
  removeIpEntry,
  updateIpEntry,
} from '../api/inventory'
import ConfirmDialog from '../components/ConfirmDialog'
import Icon from '../components/Icon'
import Modal from '../components/Modal'
import { SortTh, useSort } from '../components/inventory/SortableTable'
import UsageBar from '../components/inventory/UsageBar'
import { READ_ONLY_TITLE } from '../data/inventoryConfig'
import { useApp } from '../store/AppContext'

const OVERVIEW_COLS = [
  { key: 'name', label: 'Subnet' },
  { key: 'prefix', label: 'Prefix' },
  { key: 'used', label: 'Usage', type: 'num' },
  { key: 'assets', label: 'Asset IP', type: 'num', cls: 'inv-num' },
  { key: 'manual', label: 'Manual IP', type: 'num', cls: 'inv-num' },
  { key: 'total_used', label: 'Total Used', type: 'num', cls: 'inv-num', val: (s) => s.used },
  { key: 'free', label: 'Free IP', type: 'num', cls: 'inv-num' },
  { key: 'conflicts', label: 'Duplicates', type: 'num', cls: 'inv-num' },
]

const DETAIL_COLS = [
  { key: 'ip', label: 'IP Address', type: 'ip' },
  { key: 'department', label: 'Department' },
  { key: 'description', label: 'Description' },
  { key: 'ip_type', label: 'Type' },
  { key: 'ad_user', label: 'AD User' },
  { key: 'remark', label: 'Remark' },
  { key: 'sources', label: 'Source', val: (r) => r.sources.join(', ') },
]

function parseIpv4(raw) {
  const m = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec((raw || '').trim())
  if (!m) return null
  const octets = m.slice(1).map(Number)
  if (octets.some((x) => x > 255) || octets[3] < 1 || octets[3] > 254) return null
  return { prefix: octets.slice(0, 3).join('.'), host: octets[3] }
}

function BulkReserveModal({ initialPrefix, onClose, onSaved }) {
  const { toast } = useApp()
  const seed = initialPrefix ? `${initialPrefix}.` : ''
  const [form, setForm] = useState({
    start_ip: seed,
    end_ip: seed,
    skip_existing: true,
    department: '',
    ip_type: '',
    description: '',
    ad_user: '',
    remark: '',
  })
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const rangePreview = useMemo(() => {
    const start = parseIpv4(form.start_ip)
    const endRaw = form.end_ip.trim()
    if (!start) return null
    if (!endRaw || endRaw === seed) return { count: 1, text: `1 IP address (${form.start_ip.trim()})`, valid: true }
    const end = parseIpv4(endRaw)
    if (!end) return { count: 0, text: 'Enter a valid End IP (host .1–.254).', valid: false }
    if (start.prefix !== end.prefix) return { count: 0, text: 'Start IP and End IP must share the same /24 subnet.', valid: false }
    if (end.host < start.host) return { count: 0, text: 'End IP cannot be lower than Start IP.', valid: false }
    const count = end.host - start.host + 1
    return {
      count,
      text: `${count} IP address${count === 1 ? '' : 'es'} (${form.start_ip.trim()} – ${endRaw})`,
      valid: true,
    }
  }, [form.start_ip, form.end_ip, seed])

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (saving) return
    if (!parseIpv4(form.start_ip)) {
      return setError('Start IP must be a valid a.b.c.d address with last octet 1-254.')
    }
    const endTrimmed = form.end_ip.trim()
    const payload = {
      ...form,
      start_ip: form.start_ip.trim(),
      end_ip: !endTrimmed || endTrimmed === seed ? null : endTrimmed,
    }

    setSaving(true)
    setError('')
    const res = await bulkReserveIpEntries(payload)
    setSaving(false)
    if (!res.ok) return setError(res.error)

    const { created, skipped } = res.data
    toast(
      skipped
        ? `Reserved ${created} IP(s), ${skipped} already used and skipped.`
        : `Reserved ${created} IP address${created === 1 ? '' : 'es'}.`,
    )
    onSaved()
    onClose()
  }

  return (
    <Modal
      title="Reserve IP Range"
      subtitle="Reserve one IP or a contiguous range within a /24 subnet."
      wide
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose} disabled={saving}>
            Cancel
          </button>
          <button className="btn btn-primary" type="submit" form="ip-bulk-form" disabled={saving}>
            {saving ? 'Reserving...' : 'Reserve'}
          </button>
        </>
      }
    >
      <form id="ip-bulk-form" onSubmit={handleSubmit} noValidate>
        {error && (
          <div className="notice error" role="alert">
            <Icon name="alert" /> {error}
          </div>
        )}
        <div className="form-row">
          <div className="field">
            <label htmlFor="ip-start">Start IP *</label>
            <input
              id="ip-start"
              className="input"
              placeholder="e.g. 10.1.1.10"
              value={form.start_ip}
              onChange={(e) => setForm((p) => ({ ...p, start_ip: e.target.value }))}
              autoFocus
              maxLength={20}
            />
          </div>
          <div className="field">
            <label htmlFor="ip-end">End IP (optional)</label>
            <input
              id="ip-end"
              className="input"
              placeholder="e.g. 10.1.1.50 (blank = single IP)"
              value={form.end_ip}
              onChange={(e) => setForm((p) => ({ ...p, end_ip: e.target.value }))}
              maxLength={20}
            />
          </div>
        </div>
        {rangePreview && (
          <p className="hint" style={{ marginTop: -4, marginBottom: 12, color: rangePreview.valid ? undefined : 'var(--danger)' }}>
            {rangePreview.text}
          </p>
        )}

        <div className="form-row">
          <div className="field">
            <label htmlFor="b-dept">Department</label>
            <input
              id="b-dept"
              className="input"
              value={form.department}
              onChange={(e) => setForm((p) => ({ ...p, department: e.target.value }))}
              maxLength={160}
            />
          </div>
          <div className="field">
            <label htmlFor="b-type">Type (Printer, Server, Switch...)</label>
            <input
              id="b-type"
              className="input"
              value={form.ip_type}
              onChange={(e) => setForm((p) => ({ ...p, ip_type: e.target.value }))}
              maxLength={80}
            />
          </div>
        </div>

        <div className="field">
          <label htmlFor="b-desc">Description</label>
          <input
            id="b-desc"
            className="input"
            value={form.description}
            onChange={(e) => setForm((p) => ({ ...p, description: e.target.value }))}
          />
        </div>

        <div className="form-row">
          <div className="field">
            <label htmlFor="b-ad">AD User</label>
            <input
              id="b-ad"
              className="input"
              value={form.ad_user}
              onChange={(e) => setForm((p) => ({ ...p, ad_user: e.target.value }))}
              maxLength={160}
            />
          </div>
          <div className="field">
            <label htmlFor="b-rem">Remark</label>
            <input
              id="b-rem"
              className="input"
              value={form.remark}
              onChange={(e) => setForm((p) => ({ ...p, remark: e.target.value }))}
            />
          </div>
        </div>

        <label className="switch" style={{ marginTop: 6 }}>
          <input
            type="checkbox"
            checked={form.skip_existing}
            onChange={(e) => setForm((p) => ({ ...p, skip_existing: e.target.checked }))}
          />
          <span className="track" />
          Skip IPs already in use (Asset List or manual entries)
        </label>
      </form>
    </Modal>
  )
}

function IpEntryModal({ entryId, initialIp, onClose, onSaved }) {
  const { toast } = useApp()
  const isEdit = Boolean(entryId)
  const [form, setForm] = useState({
    ip: initialIp || '',
    department: '',
    ip_type: '',
    description: '',
    ad_user: '',
    remark: '',
  })
  const [loading, setLoading] = useState(isEdit)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!entryId) return
    let cancelled = false
    fetchIpEntry(entryId).then((res) => {
      if (cancelled) return
      if (res.ok) setForm(res.data)
      else setError(res.error)
      setLoading(false)
    })
    return () => {
      cancelled = true
    }
  }, [entryId])

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (saving || loading) return
    if (!form.ip.trim()) return setError('IP Address is required.')

    setSaving(true)
    setError('')
    const res = isEdit ? await updateIpEntry(entryId, form) : await createIpEntry(form)
    setSaving(false)
    if (!res.ok) return setError(res.error)

    toast(isEdit ? 'IP entry updated.' : 'IP reserved.')
    onSaved()
    onClose()
  }

  return (
    <Modal
      title={isEdit ? `Edit IP Entry · ${form.ip}` : 'Reserve Manual IP'}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose} disabled={saving}>
            Cancel
          </button>
          <button className="btn btn-primary" type="submit" form="ip-entry-form" disabled={saving || loading}>
            {saving ? 'Saving...' : 'Save'}
          </button>
        </>
      }
    >
      {loading ? (
        <div className="empty">
          <p>Loading IP entry...</p>
        </div>
      ) : (
        <form id="ip-entry-form" onSubmit={handleSubmit} noValidate>
          {error && (
            <div className="notice error" role="alert">
              <Icon name="alert" /> {error}
            </div>
          )}
          <div className="field">
            <label htmlFor="ip-addr">IP Address *</label>
            <input
              id="ip-addr"
              className="input"
              value={form.ip}
              readOnly={isEdit}
              onChange={(e) => setForm((p) => ({ ...p, ip: e.target.value }))}
              maxLength={20}
            />
          </div>

          <div className="form-row">
            <div className="field">
              <label htmlFor="ip-dept">Department</label>
              <input
                id="ip-dept"
                className="input"
                value={form.department}
                onChange={(e) => setForm((p) => ({ ...p, department: e.target.value }))}
                maxLength={160}
              />
            </div>
            <div className="field">
              <label htmlFor="ip-type">Type (Printer, Server, Switch...)</label>
              <input
                id="ip-type"
                className="input"
                value={form.ip_type}
                onChange={(e) => setForm((p) => ({ ...p, ip_type: e.target.value }))}
                maxLength={80}
              />
            </div>
          </div>

          <div className="field">
            <label htmlFor="ip-desc">Description</label>
            <input
              id="ip-desc"
              className="input"
              value={form.description}
              onChange={(e) => setForm((p) => ({ ...p, description: e.target.value }))}
            />
          </div>

          <div className="form-row">
            <div className="field">
              <label htmlFor="ip-ad">AD User</label>
              <input
                id="ip-ad"
                className="input"
                value={form.ad_user}
                onChange={(e) => setForm((p) => ({ ...p, ad_user: e.target.value }))}
                maxLength={160}
              />
            </div>
            <div className="field">
              <label htmlFor="ip-rem">Remark</label>
              <input
                id="ip-rem"
                className="input"
                value={form.remark}
                onChange={(e) => setForm((p) => ({ ...p, remark: e.target.value }))}
              />
            </div>
          </div>
        </form>
      )}
    </Modal>
  )
}

export default function InventoryIp() {
  const [searchParams, setSearchParams] = useSearchParams()
  const activePrefix = searchParams.get('prefix') || ''
  const { can, toast, inventoryVersion } = useApp()
  const canWrite = can('inventory_ip', 'write')

  const [overview, setOverview] = useState({ subnets: [], used: 0, total: 0, conflicts: 0 })
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [search, setSearch] = useState('')
  const [showMode, setShowMode] = useState('all')
  const [dialog, setDialog] = useState(null)
  const [exporting, setExporting] = useState(false)

  const loadOverview = useCallback(async () => {
    const res = await fetchIpOverview()
    if (res.ok) {
      setOverview(res.data)
      setLoadError('')
    } else {
      setLoadError(res.error)
    }
    setLoading(false)
  }, [])

  const loadSubnet = useCallback(async (prefix) => {
    const [ovRes, subRes] = await Promise.all([fetchIpOverview(), fetchIpSubnet(prefix)])
    if (ovRes.ok) setOverview(ovRes.data)
    if (subRes.ok) {
      setRows(subRes.rows)
      setLoadError('')
    } else {
      setLoadError(subRes.error)
    }
    setLoading(false)
  }, [])

  const reload = useCallback(() => {
    if (activePrefix) loadSubnet(activePrefix)
    else loadOverview()
  }, [activePrefix, loadOverview, loadSubnet])

  useEffect(() => {
    setLoading(true)
    reload()
  }, [reload, inventoryVersion])

  const openSubnet = (prefix) => {
    setSearch('')
    setShowMode('all')
    setSearchParams({ prefix })
  }

  const backToOverview = () => {
    setSearch('')
    setSearchParams({})
  }

  const activeSubnet = useMemo(
    () => overview.subnets.find((s) => s.prefix === activePrefix),
    [overview.subnets, activePrefix],
  )

  const filteredDetail = useMemo(() => {
    const q = search.trim().toLowerCase()
    return rows.filter((r) => {
      if (showMode === 'used' && !r.used) return false
      if (showMode === 'free' && r.used) return false
      if (!q) return true
      return [r.ip, r.department, r.description, r.ip_type, r.ad_user, r.remark].some((v) =>
        String(v || '')
          .toLowerCase()
          .includes(q),
      )
    })
  }, [rows, showMode, search])

  const ovSort = useSort(overview.subnets, OVERVIEW_COLS, '')
  const detSort = useSort(filteredDetail, DETAIL_COLS, 'ip')

  const askDelete = (entryId, ip) => {
    setDialog({
      type: 'confirm',
      title: 'Delete IP Entry?',
      message: `Delete manual reservation for ${ip}?`,
      confirmLabel: 'Delete',
      danger: true,
      onConfirm: async () => {
        const res = await removeIpEntry(entryId)
        if (!res.ok) return toast(res.error, 'error')
        toast('IP entry deleted.')
        reload()
      },
    })
  }

  const handleExport = async () => {
    if (exporting) return
    setExporting(true)
    const res = await exportIpExcel(activePrefix)
    setExporting(false)
    if (!res.ok) toast(res.error, 'error')
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{activePrefix ? activeSubnet?.name || `${activePrefix}.0 - Auto` : 'IP Usage'}</h1>
          <p>
            {activePrefix
              ? `${activePrefix}.0/24 · ${rows.filter((r) => r.used).length} used · ${rows.filter((r) => !r.used).length} free`
              : 'IPv4 /24 utilization from Asset List and manual IP entries.'}
          </p>
        </div>
        <div className="page-actions">
          {activePrefix && (
            <button className="btn" onClick={backToOverview}>
              <Icon name="chevronLeft" /> All Subnets
            </button>
          )}
          <button
            className="btn"
            onClick={handleExport}
            disabled={exporting || loading || (!activePrefix && overview.subnets.length === 0)}
          >
            <Icon name="download" /> {exporting ? 'Exporting...' : 'Export Excel'}
          </button>
          {canWrite && (
            <button
              className="btn btn-primary"
              onClick={() => setDialog({ type: 'bulk', initialPrefix: activePrefix })}
            >
              <Icon name="plus" /> Reserve IP
            </button>
          )}
        </div>
      </div>

      {!canWrite && (
        <div className="notice warn">
          <Icon name="info" />
          <span>Your access level for IP Usage is Read, so manual IP changes are disabled.</span>
        </div>
      )}
      {loadError && (
        <div className="notice error" role="alert">
          <Icon name="alert" /> {loadError}
        </div>
      )}

      {!activePrefix ? (
        <>
          <div className="inv-kpis">
            <div className="kpi-card">
              <div className="kpi-body">
                <div className="kpi-label">Subnets</div>
                <div className="kpi-value">{overview.subnets.length}</div>
              </div>
              <span className="kpi-badge badge-blue">
                <Icon name="globe" />
              </span>
            </div>
            <div className="kpi-card">
              <div className="kpi-body">
                <div className="kpi-label">Used IPs</div>
                <div className="kpi-value">{overview.used}</div>
              </div>
              <span className="kpi-badge badge-green">
                <Icon name="check" />
              </span>
            </div>
            <div className="kpi-card">
              <div className="kpi-body">
                <div className="kpi-label">Free IPs</div>
                <div className="kpi-value">{overview.total - overview.used}</div>
              </div>
              <span className="kpi-badge badge-amber">
                <Icon name="server" />
              </span>
            </div>
            <div className="kpi-card">
              <div className="kpi-body">
                <div className="kpi-label">Duplicates</div>
                <div className="kpi-value" style={overview.conflicts ? { color: 'var(--danger)' } : undefined}>
                  {overview.conflicts}
                </div>
              </div>
              <span className="kpi-badge badge-pink">
                <Icon name="alert" />
              </span>
            </div>
          </div>

          <section className="card" style={{ overflow: 'hidden' }}>
            {loading ? (
              <div className="empty">
                <p>Loading subnets...</p>
              </div>
            ) : ovSort.sorted.length === 0 ? (
              <div className="empty">
                <Icon name="globe" />
                <p>No subnets yet. Add a VLAN prefix in Master Data or assign an IP to an asset.</p>
              </div>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      {OVERVIEW_COLS.map((c) => (
                        <SortTh key={c.key} col={c} sort={ovSort.sort} onSort={ovSort.toggle} />
                      ))}
                      <th style={{ textAlign: 'right' }}>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ovSort.sorted.map((s) => (
                      <tr key={s.prefix}>
                        <td className="cell-main" data-label="Subnet">
                          <strong>{s.name}</strong>
                          {s.auto && (
                            <span className="badge badge-amber" style={{ marginLeft: 8 }}>
                              Auto
                            </span>
                          )}
                        </td>
                        <td data-label="Prefix">
                          <code>{s.prefix}.0/24</code>
                        </td>
                        <td data-label="Usage">
                          <UsageBar used={s.used} total={s.total} />
                        </td>
                        <td className="inv-num" data-label="Asset IP">
                          {s.assets}
                        </td>
                        <td className="inv-num" data-label="Manual IP">
                          {s.manual}
                        </td>
                        <td className="inv-num" data-label="Total Used">
                          <strong>{s.used}</strong>
                        </td>
                        <td className="inv-num" data-label="Free IP">
                          <strong>{s.free}</strong>
                        </td>
                        <td className="inv-num" data-label="Duplicates">
                          {s.conflicts ? <span className="badge badge-red">{s.conflicts}</span> : '0'}
                        </td>
                        <td className="cell-actions" data-label="Actions">
                          <div className="row-actions">
                            <button className="btn btn-sm" onClick={() => openSubnet(s.prefix)}>
                              View IPs
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      ) : (
        <section className="card" style={{ overflow: 'hidden' }}>
          <div className="toolbar">
            <div className="input-icon">
              <Icon name="search" />
              <input
                className="input"
                placeholder="Search IP, user, description..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                aria-label="Search subnet IPs"
              />
            </div>
            <select
              className="select"
              value={showMode}
              onChange={(e) => setShowMode(e.target.value)}
              aria-label="Filter IP availability"
            >
              <option value="all">All (254)</option>
              <option value="used">Used only</option>
              <option value="free">Free only</option>
            </select>
            <span className="count">{detSort.sorted.length} rows</span>
          </div>

          {loading ? (
            <div className="empty">
              <p>Loading subnet addresses...</p>
            </div>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    {DETAIL_COLS.map((c) => (
                      <SortTh key={c.key} col={c} sort={detSort.sort} onSort={detSort.toggle} />
                    ))}
                    <th style={{ textAlign: 'right' }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {detSort.sorted.map((r) => {
                    const hasAsset = r.sources.includes('Asset')
                    const rowCls = r.conflict ? 'inv-ip-conflict' : r.used ? 'inv-ip-used' : 'inv-ip-free'
                    return (
                      <tr key={r.ip} className={rowCls}>
                        <td className="cell-main" data-label="IP Address">
                          <strong>{r.ip}</strong>
                        </td>
                        <td data-label="Department">{r.department || '—'}</td>
                        <td data-label="Description">{r.description || '—'}</td>
                        <td data-label="Type">{r.ip_type || '—'}</td>
                        <td data-label="AD User">{r.ad_user || '—'}</td>
                        <td data-label="Remark">{r.remark || '—'}</td>
                        <td data-label="Source">
                          {r.sources.length > 0 ? (
                            <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
                              {r.sources.map((src, i) => (
                                <span
                                  key={`${src}-${i}`}
                                  className={`badge ${r.conflict ? 'badge-red' : src === 'Manual' ? 'badge-blue' : 'badge-teal'}`}
                                >
                                  {src}
                                </span>
                              ))}
                            </div>
                          ) : (
                            <span className="hint">Free</span>
                          )}
                        </td>
                        <td className="cell-actions" data-label="Actions">
                          <div className="row-actions">
                            {!r.used && (
                              <button
                                className="btn btn-sm"
                                disabled={!canWrite}
                                title={canWrite ? '' : READ_ONLY_TITLE}
                                onClick={() => setDialog({ type: 'form', entryId: null, initialIp: r.ip })}
                              >
                                Reserve
                              </button>
                            )}
                            {r.entry_id && canWrite && (
                              <>
                                <button
                                  className="btn-icon"
                                  title="Edit manual IP"
                                  aria-label={`Edit ${r.ip}`}
                                  onClick={() => setDialog({ type: 'form', entryId: r.entry_id, initialIp: r.ip })}
                                >
                                  <Icon name="edit" />
                                </button>
                                <button
                                  className="btn-icon danger"
                                  title="Delete manual IP"
                                  aria-label={`Delete ${r.ip}`}
                                  onClick={() => askDelete(r.entry_id, r.ip)}
                                >
                                  <Icon name="trash" />
                                </button>
                              </>
                            )}
                            {hasAsset && can('inventory_assets', 'read') && (
                              <Link
                                className="btn btn-sm"
                                to={`/asset-inventory/assets?search=${encodeURIComponent(r.ip)}`}
                              >
                                View Asset
                              </Link>
                            )}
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
      )}

      {dialog?.type === 'bulk' && (
        <BulkReserveModal
          initialPrefix={dialog.initialPrefix}
          onClose={() => setDialog(null)}
          onSaved={reload}
        />
      )}

      {dialog?.type === 'form' && (
        <IpEntryModal
          entryId={dialog.entryId}
          initialIp={dialog.initialIp}
          onClose={() => setDialog(null)}
          onSaved={reload}
        />
      )}

      {dialog?.type === 'confirm' && <ConfirmDialog {...dialog} onClose={() => setDialog(null)} />}
    </>
  )
}
