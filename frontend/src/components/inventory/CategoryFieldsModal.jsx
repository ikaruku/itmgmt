import { useCallback, useEffect, useState } from 'react'
import {
  createCategoryField,
  fetchCategoryFields,
  removeCategoryField,
  updateCategoryField,
} from '../../api/inventory'
import { FIELD_TYPES } from '../../data/inventoryConfig'
import { useApp } from '../../store/AppContext'
import ConfirmDialog from '../ConfirmDialog'
import Icon from '../Icon'
import Modal from '../Modal'

const EMPTY_FORM = {
  label: '',
  fieldType: 'text',
  unit: '',
  optionsText: '',
  defaultValue: '',
  isRequired: false,
  sortOrder: '',
}

// Modal for managing the dynamic columns of a category (e.g. Computer -> CPU, RAM, Harddisk).
export default function CategoryFieldsModal({ category, canWrite, onClose, onChanged }) {
  const { toast } = useApp()
  const [fields, setFields] = useState([])
  const [loading, setLoading] = useState(true)
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(EMPTY_FORM)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(null)

  const load = useCallback(async () => {
    const res = await fetchCategoryFields(category.id)
    if (res.ok) setFields(res.items)
    else setError(res.error)
    setLoading(false)
  }, [category.id])

  useEffect(() => {
    load()
  }, [load])

  const startCreate = () => {
    setEditing(null)
    setForm(EMPTY_FORM)
    setError('')
  }

  const startEdit = (f) => {
    setEditing(f)
    setForm({
      label: f.label,
      fieldType: f.field_type,
      unit: f.unit || '',
      optionsText: (f.options || []).join(', '),
      defaultValue: f.default_value || '',
      isRequired: Boolean(f.is_required),
      sortOrder: String(f.sort_order ?? 0),
    })
    setError('')
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!canWrite || saving) return
    if (!form.label.trim()) return setError('Field label is required.')

    const options =
      form.fieldType === 'select'
        ? form.optionsText
            .split(',')
            .map((s) => s.trim())
            .filter(Boolean)
        : null
    if (form.fieldType === 'select' && (!options || options.length === 0)) {
      return setError('Select fields need at least one comma-separated option.')
    }

    const defaultValue = form.defaultValue.trim() || null

    setSaving(true)
    setError('')
    const res = editing
      ? await updateCategoryField(category.id, editing.id, {
          label: form.label.trim(),
          unit: form.fieldType === 'number' ? form.unit.trim() || null : null,
          options,
          default_value: defaultValue,
          is_required: form.isRequired,
          sort_order: Number(form.sortOrder) || 0,
          is_active: editing.is_active,
        })
      : await createCategoryField(category.id, {
          label: form.label.trim(),
          field_type: form.fieldType,
          unit: form.fieldType === 'number' ? form.unit.trim() || null : null,
          options,
          default_value: defaultValue,
          is_required: form.isRequired,
          sort_order: form.sortOrder === '' ? null : Number(form.sortOrder),
        })
    setSaving(false)
    if (!res.ok) return setError(res.error)

    toast(editing ? 'Field updated.' : 'Field added.')
    startCreate()
    await load()
    onChanged()
  }

  const toggleActive = async (f) => {
    const res = await updateCategoryField(category.id, f.id, {
      label: f.label,
      unit: f.unit || null,
      options: f.field_type === 'select' ? f.options : null,
      default_value: f.default_value || null,
      is_required: f.is_required,
      sort_order: f.sort_order,
      is_active: !f.is_active,
    })
    if (!res.ok) return toast(res.error, 'error')
    toast(f.is_active ? 'Field deactivated.' : 'Field reactivated.')
    await load()
    onChanged()
  }

  const handleDelete = async (f) => {
    const res = await removeCategoryField(category.id, f.id)
    if (!res.ok) return toast(res.error, 'error')
    toast(res.data?.message || 'Field removed.')
    if (editing?.id === f.id) startCreate()
    await load()
    onChanged()
  }

  return (
    <>
      <Modal
        title={`Dynamic Fields · ${category.name}`}
        subtitle="Configure category-specific columns displayed in Asset List."
        wide
        onClose={onClose}
        footer={
          <button className="btn" onClick={onClose}>
            Close
          </button>
        }
      >
        {canWrite && (
          <form onSubmit={handleSubmit} className="card card-pad" style={{ marginBottom: 16 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
              <strong>{editing ? `Edit Field (${editing.key})` : 'Add New Field'}</strong>
              {editing && (
                <button type="button" className="btn btn-sm" onClick={startCreate}>
                  Cancel Edit
                </button>
              )}
            </div>
            {error && (
              <div className="notice error" role="alert">
                <Icon name="alert" /> {error}
              </div>
            )}
            <div className="form-row">
              <div className="field">
                <label htmlFor="cf-label">Label *</label>
                <input
                  id="cf-label"
                  className="input"
                  placeholder="e.g. CPU, RAM, Screen"
                  value={form.label}
                  onChange={(e) => setForm((p) => ({ ...p, label: e.target.value }))}
                  maxLength={80}
                />
              </div>
              <div className="field">
                <label htmlFor="cf-type">Field Type</label>
                <select
                  id="cf-type"
                  className="select"
                  value={form.fieldType}
                  disabled={Boolean(editing)}
                  onChange={(e) => setForm((p) => ({ ...p, fieldType: e.target.value, defaultValue: '' }))}
                >
                  {FIELD_TYPES.map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
                </select>
                {editing && <span className="hint">Type cannot be changed after creation.</span>}
              </div>
            </div>

            <div className="form-row">
              {form.fieldType === 'number' && (
                <div className="field">
                  <label htmlFor="cf-unit">Unit (optional)</label>
                  <input
                    id="cf-unit"
                    className="input"
                    placeholder="e.g. GB, inch, TB"
                    value={form.unit}
                    onChange={(e) => setForm((p) => ({ ...p, unit: e.target.value }))}
                    maxLength={20}
                  />
                </div>
              )}
              {form.fieldType === 'select' && (
                <div className="field">
                  <label htmlFor="cf-options">Options (comma-separated) *</label>
                  <input
                    id="cf-options"
                    className="input"
                    placeholder="e.g. Desktop, Laptop, Mini PC"
                    value={form.optionsText}
                    onChange={(e) => setForm((p) => ({ ...p, optionsText: e.target.value }))}
                  />
                </div>
              )}
              <div className="field">
                <label htmlFor="cf-default">Default Value (optional)</label>
                {form.fieldType === 'select' ? (
                  <select
                    id="cf-default"
                    className="select"
                    value={form.defaultValue}
                    onChange={(e) => setForm((p) => ({ ...p, defaultValue: e.target.value }))}
                  >
                    <option value="">— No default —</option>
                    {form.optionsText
                      .split(',')
                      .map((s) => s.trim())
                      .filter(Boolean)
                      .map((opt) => (
                        <option key={opt} value={opt}>
                          {opt}
                        </option>
                      ))}
                  </select>
                ) : (
                  <input
                    id="cf-default"
                    type={form.fieldType === 'number' ? 'number' : form.fieldType === 'date' ? 'date' : 'text'}
                    step={form.fieldType === 'number' ? 'any' : undefined}
                    className="input"
                    placeholder="Auto-filled on new assets"
                    value={form.defaultValue}
                    onChange={(e) => setForm((p) => ({ ...p, defaultValue: e.target.value }))}
                    maxLength={255}
                  />
                )}
              </div>
              <div className="field">
                <label htmlFor="cf-order">Sort Order</label>
                <input
                  id="cf-order"
                  type="number"
                  className="input"
                  placeholder="Auto"
                  value={form.sortOrder}
                  onChange={(e) => setForm((p) => ({ ...p, sortOrder: e.target.value }))}
                />
              </div>
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 6 }}>
              <label className="switch">
                <input
                  type="checkbox"
                  checked={form.isRequired}
                  onChange={(e) => setForm((p) => ({ ...p, isRequired: e.target.checked }))}
                />
                <span className="track" />
                Required when saving assets
              </label>
              <button type="submit" className="btn btn-primary btn-sm" disabled={saving}>
                <Icon name={editing ? 'check' : 'plus'} /> {saving ? 'Saving...' : editing ? 'Update Field' : 'Add Field'}
              </button>
            </div>
          </form>
        )}

        <strong>Configured Fields ({fields.length})</strong>
        {loading ? (
          <div className="empty">
            <p>Loading fields...</p>
          </div>
        ) : fields.length === 0 ? (
          <div className="empty">
            <Icon name="sliders" />
            <p>No dynamic fields defined for {category.name} yet.</p>
          </div>
        ) : (
          <div className="inv-field-list">
            {fields.map((f) => (
              <div key={f.id} className={`inv-field-row ${f.is_active ? '' : 'inactive'}`}>
                <div className="inv-field-meta">
                  <strong>{f.label}</strong>
                  <span className="badge badge-gray">{f.field_type}</span>
                  {f.unit && <span className="badge badge-blue">{f.unit}</span>}
                  {f.default_value && (
                    <span className="badge badge-teal">
                      Default: {f.default_value}
                      {f.unit ? ` ${f.unit}` : ''}
                    </span>
                  )}
                  {f.is_required && <span className="badge badge-amber">Required</span>}
                  {!f.is_active && <span className="badge badge-red">Inactive</span>}
                  {f.field_type === 'select' && f.options?.length > 0 && (
                    <span className="hint">({f.options.join(', ')})</span>
                  )}
                </div>
                {canWrite && (
                  <div className="row-actions">
                    <button className="btn btn-sm" onClick={() => startEdit(f)}>
                      Edit
                    </button>
                    {!f.is_active ? (
                      <button className="btn btn-sm" onClick={() => toggleActive(f)}>
                        Reactivate
                      </button>
                    ) : (
                      <button
                        className="btn-icon danger"
                        title="Delete or deactivate field"
                        aria-label={`Delete ${f.label}`}
                        onClick={() => setConfirmDelete(f)}
                      >
                        <Icon name="trash" />
                      </button>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </Modal>

      {confirmDelete && (
        <ConfirmDialog
          title="Delete Field?"
          message={`Remove "${confirmDelete.label}" from ${category.name}? If existing assets already have values for this field, it will be deactivated instead so saved values remain intact.`}
          confirmLabel="Continue"
          danger
          onConfirm={() => handleDelete(confirmDelete)}
          onClose={() => setConfirmDelete(null)}
        />
      )}
    </>
  )
}
