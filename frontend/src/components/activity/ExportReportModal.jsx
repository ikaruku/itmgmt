import { useState } from 'react'
import Icon from '../Icon'
import Modal from '../Modal'
import { useApp } from '../../store/AppContext'

// Shared Excel (.xlsx) export dialog for Daily Activities and Projects.
export default function ExportReportModal({
  title,
  defaultFrom = '',
  defaultTo = '',
  hasActiveFilters = false,
  onExport,
  onClose,
}) {
  const { toast } = useApp()
  const [fromDate, setFromDate] = useState(defaultFrom)
  const [toDate, setToDate] = useState(defaultTo)
  const [applyFilters, setApplyFilters] = useState(true)
  const [error, setError] = useState('')
  const [downloading, setDownloading] = useState(false)

  const handleSubmit = async (ev) => {
    ev.preventDefault()
    if (downloading) return
    if (fromDate && toDate && toDate < fromDate) {
      setError('To date cannot be earlier than From date.')
      return
    }
    setError('')
    setDownloading(true)
    const res = await onExport({ from: fromDate, to: toDate, applyFilters })
    setDownloading(false)
    if (!res.ok) {
      setError(res.error)
      return
    }
    toast(`Exported ${res.filename}.`)
    onClose()
  }

  return (
    <Modal
      title={title}
      subtitle="Download a formatted Microsoft Excel (.xlsx) report with a summary sheet."
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose} disabled={downloading}>
            Cancel
          </button>
          <button className="btn btn-primary" type="submit" form="export-form" disabled={downloading}>
            <Icon name="download" /> {downloading ? 'Exporting...' : 'Download Excel'}
          </button>
        </>
      }
    >
      <form id="export-form" onSubmit={handleSubmit} noValidate>
        {error && (
          <div className="notice error" role="alert">
            <Icon name="alert" /> {error}
          </div>
        )}
        <div className="form-row">
          <div className="field">
            <label htmlFor="ex-from">From date (optional)</label>
            <input
              id="ex-from"
              type="date"
              className="input"
              value={fromDate}
              onChange={(e) => setFromDate(e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="ex-to">To date (optional)</label>
            <input
              id="ex-to"
              type="date"
              className="input"
              value={toDate}
              onChange={(e) => setToDate(e.target.value)}
            />
          </div>
        </div>
        <p className="hint" style={{ marginBottom: 14 }}>
          Leave both dates empty to export all records regardless of date.
        </p>
        {hasActiveFilters && (
          <label className="switch" style={{ marginBottom: 8 }}>
            <input type="checkbox" checked={applyFilters} onChange={(e) => setApplyFilters(e.target.checked)} />
            <span className="track" />
            Include active search, status, and "My" filters
          </label>
        )}
      </form>
    </Modal>
  )
}
