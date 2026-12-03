import { useState } from 'react'
import Icon from '../Icon'
import Modal from '../Modal'
import { DEFAULT_PHASES, PHASE_COLORS, WORK_STATUSES } from '../../data/workConfig'
import { createProjectTask, updateProjectTask } from '../../api/projects'
import { useApp } from '../../store/AppContext'
import UserSelect from './UserSelect'

// Add / edit / view dialog for a project phase task.
export default function TaskFormModal({
  project,
  editing,
  defaultPhase,
  users,
  readOnly = false,
  onClose,
  onSaved,
}) {
  const { toast } = useApp()
  const isEdit = Boolean(editing)
  const initialPhase = editing?.phase ?? defaultPhase ?? DEFAULT_PHASES[0].name
  const matchedDefault = DEFAULT_PHASES.find((p) => p.name.toLowerCase() === initialPhase.toLowerCase())

  const [form, setForm] = useState({
    phase: initialPhase,
    phaseColor: editing?.phaseColor ?? matchedDefault?.color ?? 'teal',
    title: editing?.title ?? '',
    description: editing?.description ?? '',
    startDate: editing?.startDate ?? project.startDate,
    dueDate: editing?.dueDate ?? project.dueDate,
    status: editing?.status ?? 'accepted',
    assigneeId: editing?.assignee?.id ?? '',
    sortOrder: editing?.sortOrder ?? 0,
  })
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))

  const pickPresetPhase = (preset) => {
    setForm((f) => ({ ...f, phase: preset.name, phaseColor: preset.color }))
  }

  const validate = () => {
    const e = {}
    if (!form.phase.trim()) e.phase = 'Phase is required.'
    if (!form.title.trim()) e.title = 'Task title is required.'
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
    const res = isEdit
      ? await updateProjectTask(project.id, editing.id, form)
      : await createProjectTask(project.id, form)
    setSaving(false)
    if (!res.ok) return setErrors({ form: res.error })
    toast(isEdit ? 'Task updated.' : 'Task added.')
    onSaved()
    onClose()
  }

  const title = readOnly ? 'Task Details' : isEdit ? 'Edit Task' : 'Add Stage Task'

  return (
    <Modal
      title={title}
      subtitle={`${project.code} · ${project.name}`}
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
            <button className="btn btn-primary" type="submit" form="task-form" disabled={saving}>
              {saving ? 'Saving...' : 'Save'}
            </button>
          </>
        )
      }
    >
      <form id="task-form" onSubmit={onSubmit} noValidate>
        {errors.form && (
          <div className="notice error" role="alert">
            <Icon name="alert" /> {errors.form}
          </div>
        )}
        <div className="field">
          <label htmlFor="t-phase">Stage / Phase</label>
          {!readOnly && (
            <div className="phase-presets">
              {DEFAULT_PHASES.map((preset) => (
                <button
                  key={preset.name}
                  type="button"
                  className={`phase-chip phase-${preset.color} ${
                    form.phase.trim().toLowerCase() === preset.name.toLowerCase() ? 'active' : ''
                  }`}
                  onClick={() => pickPresetPhase(preset)}
                >
                  {preset.name}
                </button>
              ))}
            </div>
          )}
          <input
            id="t-phase"
            className={`input ${errors.phase ? 'invalid' : ''}`}
            value={form.phase}
            onChange={set('phase')}
            disabled={readOnly}
            placeholder="e.g. Planning, Execution, Monitoring, Closeout..."
            maxLength={60}
          />
          {errors.phase && <span className="error-text">{errors.phase}</span>}
        </div>

        <div className="field">
          <label>Phase color</label>
          <div className="color-pills" role="radiogroup" aria-label="Phase color">
            {PHASE_COLORS.map((c) => (
              <button
                key={c.value}
                type="button"
                className={`color-pill phase-${c.value} ${form.phaseColor === c.value ? 'active' : ''}`}
                onClick={() => !readOnly && setForm((f) => ({ ...f, phaseColor: c.value }))}
                disabled={readOnly}
                title={c.label}
                aria-pressed={form.phaseColor === c.value}
              >
                <span className="swatch" /> {c.label}
              </button>
            ))}
          </div>
        </div>

        <div className="field">
          <label htmlFor="t-title">Task title</label>
          <input
            id="t-title"
            className={`input ${errors.title ? 'invalid' : ''}`}
            value={form.title}
            onChange={set('title')}
            disabled={readOnly}
            autoFocus={!readOnly}
            placeholder="e.g. Plan initiated, Design phase, Implementation..."
            maxLength={150}
          />
          {errors.title && <span className="error-text">{errors.title}</span>}
        </div>

        <div className="field">
          <label htmlFor="t-desc">Description (optional)</label>
          <textarea
            id="t-desc"
            className="input"
            rows={2}
            value={form.description}
            onChange={set('description')}
            disabled={readOnly}
          />
        </div>

        <div className="form-row">
          <div className="field">
            <label htmlFor="t-start">Start date</label>
            <input
              id="t-start"
              type="date"
              className={`input ${errors.startDate ? 'invalid' : ''}`}
              value={form.startDate}
              onChange={set('startDate')}
              disabled={readOnly}
            />
            {errors.startDate && <span className="error-text">{errors.startDate}</span>}
          </div>
          <div className="field">
            <label htmlFor="t-due">Due date</label>
            <input
              id="t-due"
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
            <label htmlFor="t-status">Status</label>
            <select id="t-status" className="select" value={form.status} onChange={set('status')} disabled={readOnly}>
              {WORK_STATUSES.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="t-assignee">Assignee (optional)</label>
            <UserSelect
              id="t-assignee"
              users={users}
              value={form.assigneeId}
              onChange={(v) => setForm((f) => ({ ...f, assigneeId: v }))}
              disabled={readOnly}
            />
          </div>
        </div>
      </form>
    </Modal>
  )
}
