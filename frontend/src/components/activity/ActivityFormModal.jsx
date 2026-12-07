import { useState } from 'react'
import Icon from '../Icon'
import Modal from '../Modal'
import { ACTIVITY_STATUSES, PRIORITIES } from '../../data/workConfig'
import { createActivity, updateActivity } from '../../api/activities'
import { useApp } from '../../store/AppContext'
import UserSelect from './UserSelect'
import ProjectSelect, { useProjectOptions } from './ProjectSelect'

// Add / edit / view dialog for a daily activity.
// `readOnly` shows the same form with all fields disabled (Read permission).
export default function ActivityFormModal({ editing, defaultDate, users, categories = [], readOnly = false, onClose, onSaved }) {
  const { toast } = useApp()
  const projects = useProjectOptions()
  const isEdit = Boolean(editing)
  const [form, setForm] = useState({
    title: editing?.title ?? '',
    description: editing?.description ?? '',
    date: editing?.date ?? defaultDate,
    startTime: editing?.startTime ?? '',
    endTime: editing?.endTime ?? '',
    status: editing?.status ?? 'started',
    priority: editing?.priority ?? 'medium',
    assigneeId: editing?.assignee?.id ?? '',
    projectId: editing?.project?.id ?? '',
    categoryId: editing?.category?.id ?? '',
  })
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))

  const validate = () => {
    const e = {}
    if (!form.title.trim()) e.title = 'Title is required.'
    if (!form.date) e.date = 'Date is required.'
    if (form.startTime && form.endTime && form.endTime < form.startTime) {
      e.endTime = 'End time cannot be earlier than start time.'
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
    const res = isEdit ? await updateActivity(editing.id, form) : await createActivity(form)
    setSaving(false)
    if (!res.ok) return setErrors({ form: res.error })
    toast(isEdit ? 'Activity updated.' : 'Activity added.')
    onSaved()
    onClose()
  }

  const title = readOnly ? 'Activity Details' : isEdit ? 'Edit Activity' : 'Add Activity'

  return (
    <Modal
      title={title}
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
            <button className="btn btn-primary" type="submit" form="activity-form" disabled={saving}>
              {saving ? 'Saving...' : 'Save'}
            </button>
          </>
        )
      }
    >
      <form id="activity-form" onSubmit={onSubmit} noValidate>
        {errors.form && (
          <div className="notice error" role="alert">
            <Icon name="alert" /> {errors.form}
          </div>
        )}
        <div className="field">
          <label htmlFor="a-title">Title</label>
          <input
            id="a-title"
            className={`input ${errors.title ? 'invalid' : ''}`}
            value={form.title}
            onChange={set('title')}
            disabled={readOnly}
            autoFocus={!readOnly}
            maxLength={150}
          />
          {errors.title && <span className="error-text">{errors.title}</span>}
        </div>
        <div className="field">
          <label htmlFor="a-desc">Description (optional)</label>
          <textarea
            id="a-desc"
            className="input"
            rows={3}
            value={form.description}
            onChange={set('description')}
            disabled={readOnly}
          />
        </div>
        <div className="form-row">
          <div className="field">
            <label htmlFor="a-date">Date</label>
            <input
              id="a-date"
              type="date"
              className={`input ${errors.date ? 'invalid' : ''}`}
              value={form.date}
              onChange={set('date')}
              disabled={readOnly}
            />
            {errors.date && <span className="error-text">{errors.date}</span>}
          </div>
          <div className="field">
            <label htmlFor="a-start">Start time</label>
            <input id="a-start" type="time" className="input" value={form.startTime} onChange={set('startTime')} disabled={readOnly} />
          </div>
          <div className="field">
            <label htmlFor="a-end">End time</label>
            <input
              id="a-end"
              type="time"
              className={`input ${errors.endTime ? 'invalid' : ''}`}
              value={form.endTime}
              onChange={set('endTime')}
              disabled={readOnly}
            />
            {errors.endTime && <span className="error-text">{errors.endTime}</span>}
          </div>
        </div>
        <div className="form-row">
          <div className="field">
            <label htmlFor="a-status">Status</label>
            <select id="a-status" className="select" value={form.status} onChange={set('status')} disabled={readOnly}>
              {ACTIVITY_STATUSES.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="a-priority">Priority</label>
            <select id="a-priority" className="select" value={form.priority} onChange={set('priority')} disabled={readOnly}>
              {PRIORITIES.map((p) => (
                <option key={p.value} value={p.value}>
                  {p.label}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="field">
          <label htmlFor="a-category">Category (optional)</label>
          <select
            id="a-category"
            className="select"
            value={form.categoryId}
            onChange={set('categoryId')}
            disabled={readOnly}
          >
            <option value="">No category</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="a-assignee">Assignee</label>
          <UserSelect
            id="a-assignee"
            users={users}
            value={form.assigneeId}
            onChange={(v) => setForm((f) => ({ ...f, assigneeId: v }))}
            disabled={readOnly}
          />
        </div>
        <div className="field">
          <label htmlFor="a-project">Project (optional)</label>
          <ProjectSelect
            id="a-project"
            projects={projects}
            current={editing?.project}
            value={form.projectId}
            onChange={(v) => setForm((f) => ({ ...f, projectId: v }))}
            disabled={readOnly}
          />
        </div>
      </form>
    </Modal>
  )
}
