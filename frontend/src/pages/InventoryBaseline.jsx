import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  createTransaction,
  exportBaselineExcel,
  fetchLookups,
  fetchMatrix,
  fetchTransactions,
  removeTransaction,
  updateTransaction,
  uploadTransactionFiles,
} from '../api/inventory'
import ConfirmDialog from '../components/ConfirmDialog'
import Icon from '../components/Icon'
import Modal from '../components/Modal'
import { SortTh, useSort } from '../components/inventory/SortableTable'
import TransactionFilesSection from '../components/inventory/TransactionFilesSection'
import { READ_ONLY_TITLE, TX_TYPES, txLabel } from '../data/inventoryConfig'
import { useApp } from '../store/AppContext'

function todayIso() {
  return new Date().toISOString().slice(0, 10)
}

function TransactionFormModal({ editing, lookups, canWrite, onClose, onSaved }) {
  const { toast } = useApp()
  const isEdit = Boolean(editing)
  const stockDept = lookups.departments.find((d) => d.is_stock)
  const stockId = stockDept ? String(stockDept.id) : ''

  const [form, setForm] = useState({
    txDate: editing?.tx_date || todayIso(),
    txType: editing?.tx_type || 'purchase',
    fromDeptId: editing?.from_dept_id ? String(editing.from_dept_id) : '',
    toDeptId: editing?.to_dept_id ? String(editing.to_dept_id) : stockId,
    sourceName: editing?.source_name || '',
    modelId: editing?.model_id ? String(editing.model_id) : '',
    qty: editing?.qty ? String(editing.qty) : '1',
    reference: editing?.reference || '',
    notes: editing?.notes || '',
  })
  const [files, setFiles] = useState(editing?.files || [])
  const [stagedFiles, setStagedFiles] = useState([])
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const nonStockDepts = lookups.departments.filter((d) => !d.is_stock)
  const isPurchase = form.txType === 'purchase'
  const isTransfer = form.txType === 'transfer'
  const isReturn = form.txType === 'return'

  const handleTypeChange = (nextType) => {
    setForm((prev) => {
      const next = { ...prev, txType: nextType }
      if (nextType === 'purchase') {
        next.fromDeptId = ''
        next.toDeptId = stockId
      } else if (nextType === 'transfer') {
        next.fromDeptId = prev.fromDeptId || stockId
        if (next.toDeptId === stockId) next.toDeptId = ''
      } else if (nextType === 'return') {
        if (next.fromDeptId === stockId) next.fromDeptId = ''
        next.toDeptId = stockId
      }
      return next
    })
  }

  const refreshFiles = async () => {
    if (!editing) return
    const res = await fetchTransactions({})
    if (res.ok) {
      const fresh = res.items.find((t) => t.id === editing.id)
      if (fresh) setFiles(fresh.files || [])
    }
    onSaved()
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!canWrite || saving) return
    if (!form.modelId) return setError('Please select a model.')
    if (Number(form.qty) < 1) return setError('Quantity must be at least 1.')

    setSaving(true)
    setError('')
    const res = isEdit ? await updateTransaction(editing.id, form) : await createTransaction(form)
    if (!res.ok) {
      setSaving(false)
      return setError(res.error)
    }

    if (!isEdit && stagedFiles.length > 0 && res.data?.id) {
      const upRes = await uploadTransactionFiles(res.data.id, stagedFiles)
      if (!upRes.ok) {
        setSaving(false)
        toast(`Transaction saved, but file upload failed: ${upRes.error}`, 'error')
        onSaved()
        onClose()
        return
      }
    }

    setSaving(false)
    toast(isEdit ? 'Transaction updated.' : 'Transaction recorded.')
    onSaved()
    onClose()
  }

  const title = !canWrite ? 'Transaction Details' : isEdit ? 'Edit Transaction' : 'Record Baseline Transaction'

  return (
    <Modal
      title={title}
      subtitle={isEdit ? `${txLabel(editing.tx_type)} #${editing.id}` : 'Update Stock in IT and department balances.'}
      wide
      onClose={onClose}
      footer={
        !canWrite ? (
          <button className="btn" onClick={onClose}>
            Close
          </button>
        ) : (
          <>
            <button className="btn" type="button" onClick={onClose} disabled={saving}>
              Cancel
            </button>
            <button className="btn btn-primary" type="submit" form="tx-form" disabled={saving}>
              {saving ? 'Saving...' : 'Save'}
            </button>
          </>
        )
      }
    >
      <form id="tx-form" onSubmit={handleSubmit} noValidate>
        {error && (
          <div className="notice error" role="alert">
            <Icon name="alert" /> {error}
          </div>
        )}
        <div className="form-row">
          <div className="field">
            <label htmlFor="tx-type">Type *</label>
            <select
              id="tx-type"
              className="select"
              value={form.txType}
              disabled={!canWrite}
              onChange={(e) => handleTypeChange(e.target.value)}
            >
              {TX_TYPES.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="tx-date">Date *</label>
            <input
              id="tx-date"
              type="date"
              className="input"
              value={form.txDate}
              disabled={!canWrite}
              onChange={(e) => setForm((p) => ({ ...p, txDate: e.target.value }))}
            />
          </div>
        </div>

        <div className="form-row">
          <div className="field">
            <label htmlFor="tx-model">Model *</label>
            <select
              id="tx-model"
              className="select"
              value={form.modelId}
              disabled={!canWrite}
              onChange={(e) => setForm((p) => ({ ...p, modelId: e.target.value }))}
            >
              <option value="">— Select model —</option>
              {lookups.models.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name} {m.category ? `(${m.category})` : ''}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="tx-qty">Quantity *</label>
            <input
              id="tx-qty"
              type="number"
              min={1}
              className="input"
              value={form.qty}
              disabled={!canWrite}
              onChange={(e) => setForm((p) => ({ ...p, qty: e.target.value }))}
            />
          </div>
        </div>

        <div className="form-row">
          <div className="field">
            <label htmlFor="tx-from">From</label>
            {isPurchase ? (
              <input
                id="tx-from"
                className="input"
                placeholder="e.g. Vendor / Supplier name"
                value={form.sourceName}
                disabled={!canWrite}
                onChange={(e) => setForm((p) => ({ ...p, sourceName: e.target.value }))}
                maxLength={160}
              />
            ) : (
              <>
                <select
                  id="tx-from"
                  className="select"
                  value={form.fromDeptId}
                  disabled={!canWrite}
                  onChange={(e) => {
                    const nextFrom = e.target.value
                    setForm((p) => ({
                      ...p,
                      fromDeptId: nextFrom,
                      toDeptId: isTransfer && p.toDeptId === nextFrom ? '' : p.toDeptId,
                    }))
                  }}
                >
                  <option value="">— Select source —</option>
                  {(isReturn ? nonStockDepts : lookups.departments).map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
                </select>
                {isTransfer && (
                  <span className="hint">Select Stock in IT or another department for direct transfer.</span>
                )}
              </>
            )}
          </div>
          <div className="field">
            <label htmlFor="tx-to">To</label>
            <select
              id="tx-to"
              className="select"
              value={isPurchase || isReturn ? stockId : form.toDeptId}
              disabled={!canWrite || isPurchase || isReturn}
              onChange={(e) => setForm((p) => ({ ...p, toDeptId: e.target.value }))}
            >
              {isTransfer && <option value="">— Select destination —</option>}
              {(isTransfer
                ? nonStockDepts.filter((d) => String(d.id) !== String(form.fromDeptId))
                : lookups.departments
              ).map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
            {(isPurchase || isReturn) && (
              <span className="hint">
                {isPurchase ? 'Purchases always go directly into Stock in IT.' : 'Returns always go back to Stock in IT.'}
              </span>
            )}
          </div>
        </div>

        <div className="form-row">
          <div className="field">
            <label htmlFor="tx-ref">Reference (PO / Ticket / Doc No.)</label>
            <input
              id="tx-ref"
              className="input"
              value={form.reference}
              disabled={!canWrite}
              onChange={(e) => setForm((p) => ({ ...p, reference: e.target.value }))}
              maxLength={120}
            />
          </div>
          <div className="field">
            <label htmlFor="tx-notes">Notes</label>
            <input
              id="tx-notes"
              className="input"
              value={form.notes}
              disabled={!canWrite}
              onChange={(e) => setForm((p) => ({ ...p, notes: e.target.value }))}
            />
          </div>
        </div>

        <TransactionFilesSection
          txId={editing?.id || null}
          files={files}
          stagedFiles={stagedFiles}
          onStageChange={setStagedFiles}
          canWrite={canWrite}
          onUploaded={refreshFiles}
        />
      </form>
    </Modal>
  )
}

export default function InventoryBaseline() {
  const { can, toast, inventoryVersion } = useApp()
  const canWrite = can('inventory_baseline', 'write')

  const [tab, setTab] = useState('matrix')
  const [lookups, setLookups] = useState({ departments: [], categories: [], models: [], vlans: [] })
  const [matrix, setMatrix] = useState({ departments: [], rows: [], dept_totals: [], subtotal: 0, stock: 0, total: 0 })
  const [transactions, setTransactions] = useState([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [exporting, setExporting] = useState(false)

  const [matrixQuery, setMatrixQuery] = useState('')
  const [txFilters, setTxFilters] = useState({ search: '', txType: '', departmentId: '', modelId: '' })
  const [dialog, setDialog] = useState(null)

  const loadAll = useCallback(async () => {
    const [lkRes, matRes, txRes] = await Promise.all([
      fetchLookups(),
      fetchMatrix(),
      fetchTransactions(txFilters),
    ])
    const err = [lkRes, matRes, txRes].find((r) => !r.ok)
    if (err) {
      setLoadError(err.error)
    } else {
      setLoadError('')
      setLookups(lkRes.data)
      setMatrix(matRes.matrix)
      setTransactions(txRes.items)
    }
    setLoading(false)
  }, [txFilters])

  useEffect(() => {
    loadAll()
  }, [loadAll, inventoryVersion])

  const filteredMatrixRows = useMemo(() => {
    const q = matrixQuery.trim().toLowerCase()
    if (!q) return matrix.rows
    return matrix.rows.filter(
      (r) => r.name.toLowerCase().includes(q) || (r.category || '').toLowerCase().includes(q),
    )
  }, [matrix.rows, matrixQuery])

  const visibleTotals = useMemo(() => {
    const deptTotals = matrix.departments.map((_, idx) =>
      filteredMatrixRows.reduce((sum, r) => sum + (r.values[idx] || 0), 0),
    )
    const subtotal = filteredMatrixRows.reduce((sum, r) => sum + r.subtotal, 0)
    const stock = filteredMatrixRows.reduce((sum, r) => sum + r.stock, 0)
    const total = filteredMatrixRows.reduce((sum, r) => sum + r.total, 0)
    return { deptTotals, subtotal, stock, total }
  }, [matrix.departments, filteredMatrixRows])

  const txColumns = useMemo(
    () => [
      { key: 'tx_date', label: 'Date' },
      { key: 'tx_type', label: 'Type' },
      { key: 'from', label: 'From' },
      { key: 'to', label: 'To' },
      { key: 'model', label: 'Model' },
      { key: 'qty', label: 'Qty', type: 'num', cls: 'inv-num' },
      { key: 'reference', label: 'Reference' },
      { key: 'files', label: 'Files', type: 'num', val: (r) => r.files?.length || 0 },
    ],
    [],
  )
  const { sort, toggle, sorted: sortedTxs } = useSort(transactions, txColumns, '')

  const handleExport = async () => {
    if (exporting) return
    setExporting(true)
    const res = await exportBaselineExcel()
    setExporting(false)
    if (!res.ok) toast(res.error, 'error')
  }

  const askDelete = (tx) => {
    setDialog({
      type: 'confirm',
      title: 'Delete Transaction?',
      message: `Delete ${txLabel(tx.tx_type)} of ${tx.qty}x "${tx.model}"? Attached files will also be removed.`,
      confirmLabel: 'Delete',
      danger: true,
      onConfirm: async () => {
        const res = await removeTransaction(tx.id)
        if (!res.ok) {
          toast(res.error, 'error')
          return
        }
        toast('Transaction deleted.')
        loadAll()
      },
    })
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Asset Baseline</h1>
          <p>Purchase into Stock in IT, transfer to departments (populates Asset List), and track returns.</p>
        </div>
        <div className="page-actions">
          <button className="btn" onClick={handleExport} disabled={exporting}>
            <Icon name="download" /> {exporting ? 'Exporting...' : 'Export Excel'}
          </button>
          <button
            className="btn btn-primary"
            disabled={!canWrite}
            title={canWrite ? '' : READ_ONLY_TITLE}
            onClick={() => setDialog({ type: 'form', editing: null })}
          >
            <Icon name="plus" /> Record Transaction
          </button>
        </div>
      </div>

      {!canWrite && (
        <div className="notice warn">
          <Icon name="info" />
          <span>Your access level for Asset Baseline is Read, so transactions and uploads are disabled.</span>
        </div>
      )}
      {loadError && (
        <div className="notice error" role="alert">
          <Icon name="alert" /> {loadError}
        </div>
      )}

      <div className="ad-tabs" role="tablist" aria-label="Baseline views">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'matrix'}
          className={`ad-tab ${tab === 'matrix' ? 'active' : ''}`}
          onClick={() => setTab('matrix')}
        >
          <Icon name="grid" />
          <span>Balance Matrix</span>
          <span className="inv-tab-count">{matrix.rows.length}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'transactions'}
          className={`ad-tab ${tab === 'transactions' ? 'active' : ''}`}
          onClick={() => setTab('transactions')}
        >
          <Icon name="refresh" />
          <span>Transactions</span>
          <span className="inv-tab-count">{transactions.length}</span>
        </button>
      </div>

      {tab === 'matrix' ? (
        <section className="card" style={{ overflow: 'hidden' }}>
          <div className="toolbar">
            <div className="input-icon">
              <Icon name="search" />
              <input
                className="input"
                placeholder="Filter model or category..."
                value={matrixQuery}
                onChange={(e) => setMatrixQuery(e.target.value)}
                aria-label="Filter matrix models"
              />
            </div>
            <span className="count">
              {filteredMatrixRows.length} models · {matrix.departments.length} departments · Total {visibleTotals.total}
            </span>
          </div>

          {loading ? (
            <div className="empty">
              <p>Loading balance matrix...</p>
            </div>
          ) : filteredMatrixRows.length === 0 ? (
            <div className="empty">
              <Icon name="grid" />
              <p>No baseline data yet. Record a Purchase transaction to add stock into Stock in IT.</p>
            </div>
          ) : (
            <div className="inv-matrix-wrap">
              <table
                className="inv-matrix"
                style={{ minWidth: `${420 + matrix.departments.length * 115 + 210}px` }}
              >
                <thead>
                  <tr>
                    <th className="sticky-col sticky-1">Model</th>
                    <th className="sticky-col sticky-2">Category</th>
                    <th className="sticky-col sticky-3 inv-num">Stock in IT</th>
                    {matrix.departments.map((d) => (
                      <th key={d.id} className="inv-num" title={d.name}>
                        {d.name}
                      </th>
                    ))}
                    <th className="inv-num col-subtotal">Sub Total</th>
                    <th className="inv-num col-total">Total</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredMatrixRows.map((r) => (
                    <tr key={r.model_id}>
                      <td className="sticky-col sticky-1" title={r.name}>
                        <strong>{r.name}</strong>
                      </td>
                      <td className="sticky-col sticky-2">
                        {r.category ? <span className="badge badge-gray">{r.category}</span> : '—'}
                      </td>
                      <td className="sticky-col sticky-3 inv-num">{r.stock}</td>
                      {r.values.map((val, idx) => (
                        <td key={matrix.departments[idx].id} className="inv-num">
                          {val ? val : <span className="hint">0</span>}
                        </td>
                      ))}
                      <td className="inv-num col-subtotal">{r.subtotal}</td>
                      <td className="inv-num col-total">{r.total}</td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr>
                    <td className="sticky-col sticky-1">TOTAL</td>
                    <td className="sticky-col sticky-2"></td>
                    <td className="sticky-col sticky-3 inv-num">{visibleTotals.stock}</td>
                    {visibleTotals.deptTotals.map((val, idx) => (
                      <td key={matrix.departments[idx].id} className="inv-num">
                        {val}
                      </td>
                    ))}
                    <td className="inv-num col-subtotal">{visibleTotals.subtotal}</td>
                    <td className="inv-num col-total">{visibleTotals.total}</td>
                  </tr>
                </tfoot>
              </table>
            </div>
          )}
        </section>
      ) : (
        <section className="card" style={{ overflow: 'hidden' }}>
          <div className="toolbar">
            <div className="input-icon">
              <Icon name="search" />
              <input
                className="input"
                placeholder="Search reference or notes..."
                value={txFilters.search}
                onChange={(e) => setTxFilters((p) => ({ ...p, search: e.target.value }))}
                aria-label="Search transactions"
              />
            </div>
            <select
              className="select"
              value={txFilters.txType}
              onChange={(e) => setTxFilters((p) => ({ ...p, txType: e.target.value }))}
              aria-label="Filter transaction type"
            >
              <option value="">All types</option>
              {TX_TYPES.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </select>
            <select
              className="select"
              value={txFilters.departmentId}
              onChange={(e) => setTxFilters((p) => ({ ...p, departmentId: e.target.value }))}
              aria-label="Filter department"
            >
              <option value="">All departments</option>
              {lookups.departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
            <select
              className="select"
              value={txFilters.modelId}
              onChange={(e) => setTxFilters((p) => ({ ...p, modelId: e.target.value }))}
              aria-label="Filter model"
            >
              <option value="">All models</option>
              {lookups.models.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                </option>
              ))}
            </select>
            <span className="count">{sortedTxs.length} transactions</span>
          </div>

          {loading ? (
            <div className="empty">
              <p>Loading transactions...</p>
            </div>
          ) : sortedTxs.length === 0 ? (
            <div className="empty">
              <Icon name="refresh" />
              <p>No transactions match the current filter.</p>
            </div>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    {txColumns.map((c) => (
                      <SortTh key={c.key} col={c} sort={sort} onSort={toggle} />
                    ))}
                    <th style={{ textAlign: 'right' }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {sortedTxs.map((tx) => (
                    <tr key={tx.id}>
                      <td data-label="Date">{tx.tx_date}</td>
                      <td data-label="Type">
                        <span className="badge badge-teal">{txLabel(tx.tx_type)}</span>
                      </td>
                      <td data-label="From">{tx.from || <span className="hint">External</span>}</td>
                      <td data-label="To">{tx.to || '—'}</td>
                      <td className="cell-main" data-label="Model">
                        <strong>{tx.model}</strong>
                        {tx.category && <small className="cell-note">{tx.category}</small>}
                      </td>
                      <td className="inv-num" data-label="Qty">
                        <strong>{tx.qty}</strong>
                      </td>
                      <td data-label="Reference">{tx.reference || '—'}</td>
                      <td data-label="Files">
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => setDialog({ type: 'form', editing: tx })}
                          title="Manage attachments"
                        >
                          <Icon name="paperclip" /> {tx.files?.length || 0}
                        </button>
                      </td>
                      <td className="cell-actions" data-label="Actions">
                        <div className="row-actions">
                          <button
                            className="btn-icon"
                            title={canWrite ? 'Edit transaction' : 'View transaction'}
                            aria-label="Edit or view transaction"
                            onClick={() => setDialog({ type: 'form', editing: tx })}
                          >
                            <Icon name={canWrite ? 'edit' : 'eye'} />
                          </button>
                          {canWrite && (
                            <button
                              className="btn-icon danger"
                              title="Delete transaction"
                              aria-label="Delete transaction"
                              onClick={() => askDelete(tx)}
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
      )}

      {dialog?.type === 'form' && (
        <TransactionFormModal
          editing={dialog.editing}
          lookups={lookups}
          canWrite={canWrite}
          onClose={() => setDialog(null)}
          onSaved={loadAll}
        />
      )}

      {dialog?.type === 'confirm' && <ConfirmDialog {...dialog} onClose={() => setDialog(null)} />}
    </>
  )
}
