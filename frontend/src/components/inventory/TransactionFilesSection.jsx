import { useRef, useState } from 'react'
import {
  downloadTransactionFile,
  removeTransactionFile,
  uploadTransactionFiles,
} from '../../api/inventory'
import { formatBytes } from '../../data/inventoryConfig'
import { useApp } from '../../store/AppContext'
import Icon from '../Icon'

// Multi-file attachments widget used inside TransactionFormModal.
// When `txId` is null (creating a new transaction), selected files are staged via `stagedFiles` / `onStageChange`.
export default function TransactionFilesSection({
  txId,
  files = [],
  stagedFiles = [],
  onStageChange,
  canWrite,
  onUploaded,
}) {
  const { toast } = useApp()
  const inputRef = useRef(null)
  const [busy, setBusy] = useState(false)

  const handleSelect = async (fileList) => {
    const picked = Array.from(fileList || [])
    if (inputRef.current) inputRef.current.value = ''
    if (!picked.length || !canWrite || busy) return

    if (!txId) {
      onStageChange([...stagedFiles, ...picked])
      return
    }

    setBusy(true)
    const res = await uploadTransactionFiles(txId, picked)
    setBusy(false)
    if (!res.ok) return toast(res.error, 'error')
    toast(picked.length === 1 ? `Uploaded "${picked[0].name}".` : `Uploaded ${picked.length} files.`)
    onUploaded()
  }

  const handleDeleteSaved = async (f) => {
    if (!canWrite || busy) return
    setBusy(true)
    const res = await removeTransactionFile(txId, f.id)
    setBusy(false)
    if (!res.ok) return toast(res.error, 'error')
    toast(`Removed "${f.original_name}".`)
    onUploaded()
  }

  const handleDownload = async (f) => {
    const res = await downloadTransactionFile(txId, f.id, f.original_name)
    if (!res.ok) toast(res.error, 'error')
  }

  return (
    <div style={{ marginTop: 14, paddingTop: 14, borderTop: '1px solid var(--border)' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
        <div>
          <strong>Attachments</strong>
          <span className="hint" style={{ marginLeft: 8 }}>
            Any file type (Purchase, Transfer, Return).
          </span>
        </div>
        {canWrite && (
          <>
            <input ref={inputRef} type="file" multiple hidden onChange={(e) => handleSelect(e.target.files)} />
            <button
              type="button"
              className="btn btn-sm"
              disabled={busy}
              onClick={() => inputRef.current?.click()}
            >
              <Icon name="paperclip" /> {busy ? 'Uploading...' : 'Add Files'}
            </button>
          </>
        )}
      </div>

      {!txId && stagedFiles.length > 0 && (
        <div className="inv-attach-list">
          {stagedFiles.map((f, idx) => (
            <div key={`${f.name}-${idx}`} className="inv-attach-item">
              <div className="file-cell">
                <span className="badge badge-blue">NEW</span>
                <span className="file-name" title={f.name}>
                  {f.name}
                </span>
                <span className="hint">{formatBytes(f.size)}</span>
              </div>
              <button
                type="button"
                className="btn-icon danger"
                title="Remove file"
                aria-label={`Remove ${f.name}`}
                onClick={() => onStageChange(stagedFiles.filter((_, i) => i !== idx))}
              >
                <Icon name="trash" />
              </button>
            </div>
          ))}
        </div>
      )}

      {txId && files.length > 0 && (
        <div className="inv-attach-list">
          {files.map((f) => (
            <div key={f.id} className="inv-attach-item">
              <div className="file-cell">
                <Icon name="file" />
                <span className="file-name" title={f.original_name}>
                  {f.original_name}
                </span>
                <span className="hint">{formatBytes(f.size_bytes)}</span>
              </div>
              <div className="row-actions">
                <button
                  type="button"
                  className="btn-icon"
                  title="Download"
                  aria-label={`Download ${f.original_name}`}
                  onClick={() => handleDownload(f)}
                >
                  <Icon name="download" />
                </button>
                {canWrite && (
                  <button
                    type="button"
                    className="btn-icon danger"
                    title="Delete file"
                    aria-label={`Delete ${f.original_name}`}
                    disabled={busy}
                    onClick={() => handleDeleteSaved(f)}
                  >
                    <Icon name="trash" />
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {((txId && files.length === 0) || (!txId && stagedFiles.length === 0)) && (
        <p className="hint" style={{ margin: '4px 0 0' }}>
          No files attached yet.
        </p>
      )}
    </div>
  )
}
