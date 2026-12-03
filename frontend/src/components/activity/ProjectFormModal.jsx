import { useState } from 'react'
import Icon from '../Icon'
import Modal from '../Modal'
import { PRIORITIES, WORK_STATUSES } from '../../data/workConfig'
import { createProject, updateProject } from '../../api/projects'
import { useApp } from '../../store/AppContext'
import UserSelect from './UserSelect'

// Add / edit / view dialog for a project. `readOnly` disables every field (Read permission).
export default function ProjectFormModal({ editing, defaultDate, users, readOnly = false, onClose, onSaved }) {
  const { toast } = useApp()
  const isEdit = Boolean(editing)
  const [form, setForm] = useState({
    name: editing?.name ?? '',
    description: editing?.description ?? '',
    startDate: editing?.startDate ?? defaultDate,
    dueDate: editing?.dueDate ?? defaultDate,
    status: editing?.status ?? 'accepted',
    priority: editing?.priority ?? 'medium',
    ownerId: editing?.owner?.id ?? '',
  })
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))

  const validate = () => {
    const e = {}
    if (!form.name.trim()) e.name = 'Project name is required.'
    if (!form.startDate) e.startDate = 'Start date is required.'
    if (!form.dueDate) e.dueDate = 'Due date is required.'
    if (form.startDate && form.dueDate && form.dueDate < form.startDate) {
      e.dueDate = 'Due date cannot be earlier than start date.'
    }
    return e
  }

  const onSubmit = async (ev) => {
    ev.preventDefault()
    if (saving || readOnly) return
    const e = validate()
    setErrors(e)
    if (Object.keys(e).length) return

    setSaving(true)
    const res = isEdit ? await updateProject(editing.id, form) : await createProject(form)
    setSaving(false)
    if (!res.ok) return setErrors({ form: res.error })
    toast(isEdit ? 'Project updated.' : 'Project added.')
    onSaved()
    onClose()
  }

  const title = readOnly ? 'Project Details' : isEdit ? 'Edit Project' : 'Add Project'

  return (
    <Modal
      wide
      title={title}
      subtitle={isEdit ? editing.code : undefined}
      onClose={onClose}
      footer={
        readOnly ? (
          <button className="btn" onClick={onClose}>
            Close
          </button>
        ) : (
          <>
            <button className="btn" type="button" onClick={onClose} disabled={saving}>
              Cancel
            </button>
            <button className="btn btn-primary" type="submit" form="project-form" disabled={saving}>
              {saving ? 'Saving...' : 'Save'}
            </button>
          </>
        )
      }
    >
      <form id="project-form" onSubmit={onSubmit} noValidate>
        {errors.form && (
          <div className="notice error" role="alert">
            <Icon name="alert" /> {errors.form}
          </div>
        )}
        <div className="field">
          <label htmlFor="p-name">Project name</label>
          <input
            id="p-name"
            className={`input ${errors.name ? 'invalid' : ''}`}
            value={form.name}
            onChange={set('name')}
            disabled={readOnly}
            autoFocus={!readOnly}
            maxLength={150}
          />
          {errors.name && <span className="error-text">{errors.name}</span>}
        </div>
        <div className="field">
          <label htmlFor="p-desc">Description (optional)</label>
          <textarea id="p-desc" className="input" rows={3} value={form.description} onChange={set('description')} disabled={readOnly} />
        </div>
        <div className="form-row">
          <div className="field">
            <label htmlFor="p-start">Start date</label>
            <input
              id="p-start"
              type="date"
              className={`input ${errors.startDate ? 'invalid' : ''}`}
              value={form.startDate}
              onChange={set('startDate')}
              disabled={readOnly}
            />
            {errors.startDate && <span className="error-text">{errors.startDate}</span>}
          </div>
          <div className="field">
            <label htmlFor="p-due">Due date</label>
            <input
              id="p-due"
              type="date"
              className={`input ${errors.dueDate ? 'invalid' : ''}`}
              value={form.dueDate}
              onChange={set('dueDate')}
              disabled={readOnly}
            />
            {errors.dueDate && <span className="error-text">{errors.dueDate}</span>}
          </div>
        </div>
        <div className="form-row">
          <div className="field">
            <label htmlFor="p-status">Status</label>
            <select id="p-status" className="select" value={form.status} onChange={set('status')} disabled={readOnly}>
              {WORK_STATUSES.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="p-priority">Priority</label>
            <select id="p-priority" className="select" value={form.priority} onChange={set('priority')} disabled={readOnly}>
              {PRIORITIES.map((p) => (
                <option key={p.value} value={p.value}>
                  {p.label}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="field">
          <label htmlFor="p-owner">Project owner</label>
          <UserSelect
            id="p-owner"
            users={users}
            value={form.ownerId}
            onChange={(v) => setForm((f) => ({ ...f, ownerId: v }))}
            disabled={readOnly}
            emptyLabel="No owner"
          />
          <span className="hint">Stage team members are assigned directly on each stage task.</span>
        </div>
      </form>
    </Modal>
  )
}
