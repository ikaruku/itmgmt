import { useState } from 'react'
import { useApp } from '../../store/AppContext'
import { CATEGORY_COLORS } from '../../data/workConfig'
import Modal from '../Modal'
import Icon from '../Icon'
import {
  createActivityCategory,
  updateActivityCategory,
  removeActivityCategory,
} from '../../api/activities'

function pickNextColor(categories) {
  const used = new Set(categories.map((c) => c.color))
  const available = CATEGORY_COLORS.find((c) => c.value !== 'gray' && !used.has(c.value))
  return available ? available.value : 'green'
}

function ColorPicker({ value, onChange, disabled }) {
  return (
    <div className="cat-color-picker" role="radiogroup" aria-label="Category color">
      {CATEGORY_COLORS.map((opt) => {
        const selected = value === opt.value
        return (
          <button
            key={opt.value}
            type="button"
            role="radio"
            aria-checked={selected}
            className={`cat-color-chip color-${opt.value} ${selected ? 'selected' : ''}`}
            onClick={() => onChange(opt.value)}
            disabled={disabled}
          >
            <i className="dot" /> {opt.label}
          </button>
        )
      })}
    </div>
  )
}

export default function ActivityCategoriesModal({
  categories,
  readOnly = false,
  onClose,
  onSaved,
}) {
  const { toast } = useApp()
  const [newName, setNewName] = useState('')
  const [newColor, setNewColor] = useState(() => pickNextColor(categories))
  const [editingId, setEditingId] = useState(null)
  const [editingName, setEditingName] = useState('')
  const [editingColor, setEditingColor] = useState('green')
  const [deletingId, setDeletingId] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function handleAdd(e) {
    e.preventDefault()
    const clean = newName.trim()
    if (!clean || busy) return
    setBusy(true)
    setError('')
    const res = await createActivityCategory(clean, newColor)
    setBusy(false)
    if (!res.ok) {
      setError(res.error || 'Failed to create category.')
      return
    }
    setNewName('')
    setNewColor(pickNextColor([...categories, res.data]))
    toast(`Category "${res.data.name}" added`)
    onSaved?.()
  }

  function startEdit(cat) {
    setDeletingId(null)
    setEditingId(cat.id)
    setEditingName(cat.name)
    setEditingColor(cat.color || 'green')
    setError('')
  }

  function cancelEdit() {
    setEditingId(null)
    setEditingName('')
    setEditingColor('green')
    setError('')
  }

  async function handleSaveEdit(e, id) {
    e.preventDefault()
    const clean = editingName.trim()
    if (!clean || busy) return
    setBusy(true)
    setError('')
    const res = await updateActivityCategory(id, clean, editingColor)
    setBusy(false)
    if (!res.ok) {
      setError(res.error || 'Failed to update category.')
      return
    }
    setEditingId(null)
    setEditingName('')
    toast(`Category updated to "${res.data.name}"`)
    onSaved?.()
  }

  async function handleDelete(cat) {
    if (busy) return
    setBusy(true)
    setError('')
    const res = await removeActivityCategory(cat.id)
    setBusy(false)
    if (!res.ok) {
      setError(res.error || 'Failed to delete category.')
      setDeletingId(null)
      return
    }
    setDeletingId(null)
    toast(`Category "${cat.name}" deleted`)
    onSaved?.()
  }

  return (
    <Modal
      title="Activity Categories"
      subtitle="Manage category names and default label/calendar colors for Daily Activities."
      onClose={onClose}
      wide
      footer={
        <button type="button" className="btn" onClick={onClose}>
          Close
        </button>
      }
    >
      {error && (
        <div className="notice error" style={{ marginBottom: 12 }}>
          <Icon name="alert" /> {error}
        </div>
      )}

      {!readOnly && (
        <form
          className="card"
          onSubmit={handleAdd}
          style={{ padding: 14, marginBottom: 14 }}
        >
          <div className="field">
            <label htmlFor="cat-new-name">Add Category</label>
            <div style={{ display: 'flex', gap: 8 }}>
              <input
                id="cat-new-name"
                className="input"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="e.g. Support User, Monthly, Troubleshooting"
                maxLength={80}
                disabled={busy}
              />
              <button
                type="submit"
                className="btn btn-primary"
                disabled={busy || !newName.trim()}
              >
                <Icon name="plus" /> Add
              </button>
            </div>
          </div>

          <div className="field" style={{ marginBottom: 0 }}>
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 8,
                marginBottom: 6,
              }}
            >
              <label style={{ margin: 0 }}>Default Color</label>
              <span className={`badge category-badge color-${newColor}`}>
                <i className="dot" /> {newName.trim() || 'Label Preview'}
              </span>
            </div>
            <ColorPicker value={newColor} onChange={setNewColor} disabled={busy} />
          </div>
        </form>
      )}

      <div style={{ marginBottom: 8 }}>
        <strong>Configured Categories ({categories.length})</strong>
      </div>

      {categories.length === 0 ? (
        <p className="muted" style={{ margin: '8px 0' }}>
          No categories configured yet.
        </p>
      ) : (
        <div className="inv-field-list">
          {categories.map((cat) => (
            <div key={cat.id} className="inv-field-row">
              {editingId === cat.id ? (
                <form
                  onSubmit={(e) => handleSaveEdit(e, cat.id)}
                  style={{ display: 'flex', flexDirection: 'column', gap: 10, width: '100%' }}
                >
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                    <input
                      className="input"
                      value={editingName}
                      onChange={(e) => setEditingName(e.target.value)}
                      maxLength={80}
                      autoFocus
                      disabled={busy}
                      aria-label="Category name"
                    />
                    <button
                      type="submit"
                      className="btn btn-sm btn-primary"
                      disabled={busy || !editingName.trim()}
                    >
                      Save
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={cancelEdit}
                      disabled={busy}
                    >
                      Cancel
                    </button>
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                    <ColorPicker
                      value={editingColor}
                      onChange={setEditingColor}
                      disabled={busy}
                    />
                  </div>
                </form>
              ) : (
                <>
                  <div className="inv-field-meta">
                    <span className={`badge category-badge color-${cat.color || 'green'}`}>
                      <i className="dot" /> {cat.name}
                    </span>
                    <span className="muted" style={{ fontSize: 12 }}>
                      {cat.used} {cat.used === 1 ? 'activity' : 'activities'}
                    </span>
                  </div>
                  {!readOnly && (
                    <div className="inv-field-actions">
                      {deletingId === cat.id ? (
                        <>
                          <button
                            type="button"
                            className="btn btn-sm btn-danger"
                            disabled={busy}
                            onClick={() => handleDelete(cat)}
                          >
                            Confirm
                          </button>
                          <button
                            type="button"
                            className="btn btn-sm"
                            disabled={busy}
                            onClick={() => setDeletingId(null)}
                          >
                            Cancel
                          </button>
                        </>
                      ) : (
                        <>
                          <button
                            type="button"
                            className="btn btn-sm"
                            disabled={busy}
                            onClick={() => startEdit(cat)}
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            className="btn-icon danger"
                            disabled={busy || cat.used > 0}
                            onClick={() => setDeletingId(cat.id)}
                            title={
                              cat.used > 0
                                ? `Used by ${cat.used} activity(ies) and cannot be deleted`
                                : 'Delete category'
                            }
                            aria-label={`Delete ${cat.name}`}
                          >
                            <Icon name="trash" />
                          </button>
                        </>
                      )}
                    </div>
                  )}
                </>
              )}
            </div>
          ))}
        </div>
      )}
    </Modal>
  )
}
