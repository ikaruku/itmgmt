import { useRef, useState } from 'react'
import { useApp } from '../../store/AppContext'
import { downloadProjectFile, uploadProjectFiles } from '../../api/projects'
import Icon from '../Icon'

const ACCEPTED = '.pdf,.doc,.docx,.xls,.xlsx,.csv,.ppt,.pptx,.txt,.png,.jpg,.jpeg,.webp,.zip'

const dateFmt = new Intl.DateTimeFormat('en-US', {
  month: 'short',
  day: 'numeric',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

function formatBytes(bytes) {
  if (!bytes) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function fileBadge(name = '') {
  const ext = (name.split('.').pop() || '').toLowerCase()
  if (['xls', 'xlsx', 'csv'].includes(ext)) return { label: ext.toUpperCase(), cls: 'badge-green' }
  if (['doc', 'docx', 'txt'].includes(ext)) return { label: ext.toUpperCase(), cls: 'badge-blue' }
  if (ext === 'pdf') return { label: 'PDF', cls: 'badge-red' }
  if (['ppt', 'pptx'].includes(ext)) return { label: ext.toUpperCase(), cls: 'badge-amber' }
  if (['png', 'jpg', 'jpeg', 'webp'].includes(ext)) return { label: ext.toUpperCase(), cls: 'badge-purple' }
  return { label: ext ? ext.toUpperCase() : 'FILE', cls: 'badge-gray' }
}

// Multi-file upload + attachment list for a single project.
export default function ProjectFilesSection({ projectId, files = [], canWrite, onChanged, onAskDelete }) {
  const { toast } = useApp()
  const inputRef = useRef(null)
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(false)

  const handleFiles = async (fileList) => {
    const selected = Array.from(fileList || [])
    if (!selected.length || !canWrite || uploading) return
    setUploading(true)
    const res = await uploadProjectFiles(projectId, selected)
    setUploading(false)
    if (inputRef.current) inputRef.current.value = ''
    if (!res.ok) return toast(res.error, 'error')
    toast(selected.length === 1 ? `Uploaded "${selected[0].name}".` : `Uploaded ${selected.length} files.`)
    onChanged()
  }

  const handleDownload = async (file) => {
    const res = await downloadProjectFile(projectId, file.id, file.name)
    if (!res.ok) toast(res.error, 'error')
  }

  return (
    <section className="card" style={{ overflow: 'hidden', marginTop: 18 }}>
      <div className="toolbar">
        <div>
          <strong>Project Files</strong>
          <span className="hint" style={{ marginLeft: 10 }}>
            Excel, Word, PDF, PowerPoint, images, and ZIP (max 20 MB per file).
          </span>
        </div>
        <span className="count">
          {files.length} {files.length === 1 ? 'file' : 'files'}
        </span>
      </div>

      {canWrite && (
        <div className="upload-area-wrap">
          <div
            className={`dropzone ${dragging ? 'dragging' : ''} ${uploading ? 'busy' : ''}`}
            onDragOver={(e) => {
              e.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault()
              setDragging(false)
              handleFiles(e.dataTransfer.files)
            }}
            onClick={() => !uploading && inputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if ((e.key === 'Enter' || e.key === ' ') && !uploading) {
                e.preventDefault()
                inputRef.current?.click()
              }
            }}
            aria-label="Upload project files"
          >
            <input
              ref={inputRef}
              type="file"
              multiple
              accept={ACCEPTED}
              hidden
              onChange={(e) => handleFiles(e.target.files)}
            />
            <Icon name="plus" />
            <div>
              <strong>{uploading ? 'Uploading files...' : 'Click to choose files or drag and drop here'}</strong>
              <small>You can select multiple files at once.</small>
            </div>
          </div>
        </div>
      )}

      {files.length === 0 ? (
        <div className="empty">
          <Icon name="file" />
          <p>No files attached to this project yet.</p>
        </div>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>File</th>
                <th>Size</th>
                <th>Uploaded By</th>
                <th>Uploaded At</th>
                <th style={{ textAlign: 'right' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {files.map((f) => {
                const badge = fileBadge(f.name)
                return (
                  <tr key={f.id}>
                    <td className="cell-main" data-label="File">
                      <div className="file-cell">
                        <span className={`badge ${badge.cls}`}>{badge.label}</span>
                        <span className="file-name" title={f.name}>
                          {f.name}
                        </span>
                      </div>
                    </td>
                    <td data-label="Size">{formatBytes(f.sizeBytes)}</td>
                    <td data-label="Uploaded By">{f.uploader ? f.uploader.fullName : 'Unknown'}</td>
                    <td data-label="Uploaded At">{f.createdAt ? dateFmt.format(new Date(f.createdAt)) : '-'}</td>
                    <td className="cell-actions" data-label="Actions">
                      <div className="row-actions">
                        <button
                          className="btn-icon"
                          onClick={() => handleDownload(f)}
                          title="Download file"
                          aria-label={`Download ${f.name}`}
                        >
                          <Icon name="download" />
                        </button>
                        {canWrite && (
                          <button
                            className="btn-icon danger"
                            onClick={() => onAskDelete(f)}
                            title="Delete file"
                            aria-label={`Delete ${f.name}`}
                          >
                            <Icon name="trash" />
                          </button>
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
  )
}
