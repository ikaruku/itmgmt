import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useApp } from '../store/AppContext'
import {
  changeProjectStatus,
  changeProjectTaskStatus,
  exportProjectDetailExcel,
  fetchProjectDetail,
  normalizeTask,
  removeProject,
  removeProjectFile,
  removeProjectTask,
  reorderProjectTasks,
} from '../api/projects'
import { WORK_STATUSES } from '../data/workConfig'
import { formatDay } from '../utils/dateHelpers'
import Avatar from '../components/Avatar'
import ConfirmDialog from '../components/ConfirmDialog'
import Icon from '../components/Icon'
import PriorityBadge from '../components/activity/PriorityBadge'
import ProjectFilesSection from '../components/activity/ProjectFilesSection'
import ProjectFormModal from '../components/activity/ProjectFormModal'
import ProjectGantt from '../components/activity/ProjectGantt'
import StatusBadge from '../components/activity/StatusBadge'
import StatusSelect from '../components/activity/StatusSelect'
import TaskFormModal from '../components/activity/TaskFormModal'
import { useAssignableUsers } from '../components/activity/UserSelect'

const READ_ONLY_TITLE = 'You have Read-only access to this module'

export default function ProjectDetail() {
  const { projectId } = useParams()
  const navigate = useNavigate()
  const { can, toast, projectVersion } = useApp()
  const canWrite = can('projects', 'write')
  const assignableUsers = useAssignableUsers()

  const [project, setProject] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [dialog, setDialog] = useState(null) // { type: 'editProject' | 'task' | 'confirm', ... }
  const [exporting, setExporting] = useState(false)
  const [reordering, setReordering] = useState(false)

  const load = useCallback(async () => {
    const res = await fetchProjectDetail(projectId)
    if (res.ok) {
      setProject(res.project)
      setError('')
    } else {
      setError(res.error)
    }
    setLoading(false)
  }, [projectId])

  useEffect(() => {
    load()
  }, [load, projectVersion])

  const summary = useMemo(() => {
    const tasks = project?.tasks ?? []
    const total = tasks.length
    const completed = tasks.filter((t) => t.status === 'completed').length
    const active = tasks.filter((t) => t.status !== 'completed' && t.status !== 'cancelled').length
    const phases = new Set(tasks.map((t) => t.phase.trim().toLowerCase())).size
    const percent = total ? Math.round((completed / total) * 100) : 0
    return { total, completed, active, phases, percent }
  }, [project])

  const close = () => setDialog(null)

  const handleProjectStatus = async (status) => {
    const res = await changeProjectStatus(project.id, status)
    if (!res.ok) return toast(res.error, 'error')
    toast('Project status updated.')
    load()
  }

  const handleTaskStatus = async (task, status) => {
    const res = await changeProjectTaskStatus(project.id, task.id, status)
    if (!res.ok) return toast(res.error, 'error')
    toast('Task status updated.')
    load()
  }

  const persistTaskOrder = async (orderedTasks, successMessage = '') => {
    if (reordering || !project) return
    const previousTasks = project.tasks ?? []
    setProject((prev) =>
      prev ? { ...prev, tasks: orderedTasks.map((t, i) => ({ ...t, sortOrder: i + 1 })) } : prev,
    )
    setReordering(true)
    const res = await reorderProjectTasks(
      project.id,
      orderedTasks.map((t) => t.id),
    )
    setReordering(false)
    if (!res.ok) {
      setProject((prev) => (prev ? { ...prev, tasks: previousTasks } : prev))
      toast(res.error || 'Failed to reorder tasks.', 'error')
      return
    }
    setProject((prev) => (prev ? { ...prev, tasks: res.data.map(normalizeTask) } : prev))
    if (successMessage) toast(successMessage)
  }

  const moveTask = (index, delta) => {
    const current = project?.tasks ?? []
    const targetIndex = index + delta
    if (targetIndex < 0 || targetIndex >= current.length) return
    const next = [...current]
    ;[next[index], next[targetIndex]] = [next[targetIndex], next[index]]
    persistTaskOrder(next)
  }

  const handleSortByDate = () => {
    const current = project?.tasks ?? []
    if (current.length < 2) return
    const sorted = [...current].sort(
      (a, b) =>
        a.startDate.localeCompare(b.startDate) ||
        a.dueDate.localeCompare(b.dueDate) ||
        a.title.localeCompare(b.title) ||
        a.id - b.id,
    )
    persistTaskOrder(sorted, 'Stage tasks sorted by date.')
  }

  const handleExport = async () => {
    if (exporting || !project) return
    setExporting(true)
    const res = await exportProjectDetailExcel(project.id, project.code)
    setExporting(false)
    if (!res.ok) return toast(res.error, 'error')
    toast(`Exported ${res.filename}.`)
  }

  const askDeleteProject = () =>
    setDialog({
      type: 'confirm',
      title: 'Delete project?',
      message: `${project.code} "${project.name}" and all its stage tasks will be permanently deleted.`,
      confirmLabel: 'Delete Project',
      danger: true,
      onConfirm: async () => {
        const res = await removeProject(project.id)
        if (!res.ok) {
          toast(res.error, 'error')
          return false
        }
        toast('Project deleted.')
        navigate('/activity/projects', { replace: true })
        return true
      },
    })

  const askDeleteTask = (task) =>
    setDialog({
      type: 'confirm',
      title: 'Delete task?',
      message: `Remove "${task.title}" (${task.phase}) from this project?`,
      confirmLabel: 'Delete',
      danger: true,
      onConfirm: async () => {
        const res = await removeProjectTask(project.id, task.id)
        if (!res.ok) {
          toast(res.error, 'error')
          return false
        }
        toast('Task deleted.')
        load()
        return true
      },
    })

  const askDeleteFile = (file) =>
    setDialog({
      type: 'confirm',
      title: 'Delete file?',
      message: `"${file.name}" will be permanently deleted from this project.`,
      confirmLabel: 'Delete',
      danger: true,
      onConfirm: async () => {
        const res = await removeProjectFile(project.id, file.id)
        if (!res.ok) {
          toast(res.error, 'error')
          return false
        }
        toast('File deleted.')
        load()
        return true
      },
    })

  if (loading) {
    return (
      <div className="card module-card">
        <p>Loading project...</p>
      </div>
    )
  }

  if (error || !project) {
    return (
      <div className="card module-card">
        <div className="notice error">
          <Icon name="alert" /> {error || 'Project not found.'}
        </div>
        <Link className="btn" to="/activity/projects">
          <Icon name="chevronLeft" /> Back to Projects
        </Link>
      </div>
    )
  }

  const tasks = project.tasks ?? []

  return (
    <>
      <div className="page-head">
        <div>
          <div className="crumb-row">
            <Link to="/activity/projects" className="back-link">
              <Icon name="chevronLeft" /> Back to Projects
            </Link>
            <span className="badge badge-gray">{project.code}</span>
            <PriorityBadge priority={project.priority} />
          </div>
          <h1>{project.name}</h1>
          <p>{project.description || 'Project timeline and stage breakdown summary.'}</p>
        </div>
        <div className="page-actions">
          <button className="btn" onClick={handleExport} disabled={exporting}>
            <Icon name="download" /> {exporting ? 'Exporting...' : 'Export Excel'}
          </button>
          <button
            className="btn"
            disabled={!canWrite}
            onClick={() => setDialog({ type: 'editProject' })}
            title={canWrite ? '' : READ_ONLY_TITLE}
          >
            <Icon name="edit" /> Edit Project
          </button>
          <button
            className="btn btn-primary"
            disabled={!canWrite}
            onClick={() => setDialog({ type: 'task', editing: null })}
            title={canWrite ? '' : READ_ONLY_TITLE}
          >
            <Icon name="plus" /> Add Stage Task
          </button>
        </div>
      </div>

      {!canWrite && (
        <div className="notice warn">
          <Icon name="info" />
          <span>Your access level for this module is Read, so data is view-only.</span>
        </div>
      )}

      {/* Project Overview Summary Strip */}
      <section className="card project-meta-card">
        <div className="project-meta-grid">
          <div className="meta-box">
            <span className="meta-label">Timeline</span>
            <strong>
              {formatDay(project.startDate)} - {formatDay(project.dueDate)}
            </strong>
          </div>
          <div className="meta-box">
            <span className="meta-label">Owner</span>
            {project.owner ? (
              <div className="cell-user">
                <Avatar name={project.owner.fullName} size="sm" />
                <strong>{project.owner.fullName}</strong>
              </div>
            ) : (
              <span className="badge badge-gray">No owner</span>
            )}
          </div>
          <div className="meta-box">
            <span className="meta-label">Stage Assignees</span>
            <span title={project.members.map((m) => m.fullName).join(', ')}>
              <strong>{project.members.length}</strong> assigned
            </span>
          </div>
          <div className="meta-box">
            <span className="meta-label">Status</span>
            {canWrite ? (
              <StatusSelect value={project.status} onChange={handleProjectStatus} />
            ) : (
              <StatusBadge status={project.status} />
            )}
          </div>
          <div className="meta-box">
            <span className="meta-label">Stages &amp; Progress</span>
            <div className="progress-inline">
              <strong>
                {summary.completed}/{summary.total} {summary.total === 1 ? 'task' : 'tasks'} ({summary.percent}%)
              </strong>
              <span className="hint">
                {summary.phases} {summary.phases === 1 ? 'stage' : 'stages'}
              </span>
            </div>
            <div className="progress-track" aria-label={`Completion ${summary.percent}%`}>
              <span className="progress-fill" style={{ width: `${summary.percent}%` }} />
            </div>
          </div>
        </div>
      </section>

      {/* Gantt Chart Summary */}
      <section className="card" style={{ overflow: 'hidden', marginBottom: 18 }}>
        <div className="toolbar">
          <div>
            <strong>Timeline &amp; Stages Summary</strong>
            <span className="hint" style={{ marginLeft: 10 }}>
              Click any bar or task name to inspect or edit.
            </span>
          </div>
          <span className="count">
            {summary.phases} {summary.phases === 1 ? 'stage' : 'stages'} · {summary.total}{' '}
            {summary.total === 1 ? 'task' : 'tasks'}
          </span>
        </div>

        {tasks.length === 0 ? (
          <div className="empty">
            <Icon name="layers" />
            <p>No stages or tasks yet. Add stages like Planning, Execution, Monitoring, and Closeout.</p>
            {canWrite && (
              <button className="btn btn-primary" style={{ marginTop: 12 }} onClick={() => setDialog({ type: 'task' })}>
                <Icon name="plus" /> Add First Stage Task
              </button>
            )}
          </div>
        ) : (
          <ProjectGantt
            project={project}
            tasks={tasks}
            onTaskClick={(task) => setDialog({ type: 'task', editing: task })}
          />
        )}
      </section>

      {/* Detailed Task List (also serves mobile users comfortably) */}
      {tasks.length > 0 && (
        <section className="card" style={{ overflow: 'hidden' }}>
          <div className="toolbar">
            <strong>Stage Tasks</strong>
            <span className="count">{summary.active} active</span>
            {canWrite && tasks.length > 1 && (
              <button
                type="button"
                className="btn btn-sm"
                onClick={handleSortByDate}
                disabled={reordering}
                title="Sort stage tasks chronologically by start and due date (updates timeline order)"
              >
                <Icon name="calendar" /> Sort by Date
              </button>
            )}
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Stage</th>
                  <th>Task</th>
                  <th>Timeline</th>
                  <th>Assignee</th>
                  <th>Status</th>
                  <th style={{ textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {tasks.map((t, idx) => (
                  <tr key={t.id}>
                    <td data-label="Stage">
                      <span className={`badge phase-badge phase-${t.phaseColor}`}>{t.phase}</span>
                    </td>
                    <td className="cell-main" data-label="Task">
                      <strong>{t.title}</strong>
                      {t.description && <small className="cell-note">{t.description}</small>}
                    </td>
                    <td data-label="Timeline">
                      {formatDay(t.startDate)} - {formatDay(t.dueDate)}
                    </td>
                    <td data-label="Assignee">
                      {t.assignee ? (
                        <div className="cell-user">
                          <Avatar name={t.assignee.fullName} size="sm" />
                          <span>{t.assignee.fullName}</span>
                        </div>
                      ) : (
                        <span className="badge badge-gray">Unassigned</span>
                      )}
                    </td>
                    <td data-label="Status">
                      {canWrite ? (
                        <StatusSelect
                          value={t.status}
                          statuses={WORK_STATUSES}
                          onChange={(s) => handleTaskStatus(t, s)}
                        />
                      ) : (
                        <StatusBadge status={t.status} />
                      )}
                    </td>
                    <td className="cell-actions" data-label="Actions">
                      <div className="row-actions">
                        {canWrite && tasks.length > 1 && (
                          <>
                            <button
                              type="button"
                              className="btn-icon"
                              disabled={reordering || idx === 0}
                              onClick={() => moveTask(idx, -1)}
                              title="Move up"
                              aria-label={`Move ${t.title} up`}
                            >
                              <Icon name="arrowUp" />
                            </button>
                            <button
                              type="button"
                              className="btn-icon"
                              disabled={reordering || idx === tasks.length - 1}
                              onClick={() => moveTask(idx, 1)}
                              title="Move down"
                              aria-label={`Move ${t.title} down`}
                            >
                              <Icon name="arrowDown" />
                            </button>
                          </>
                        )}
                        <button
                          className="btn-icon"
                          onClick={() => setDialog({ type: 'task', editing: t })}
                          title={canWrite ? 'Edit task' : 'View task'}
                          aria-label={canWrite ? 'Edit task' : 'View task'}
                        >
                          <Icon name={canWrite ? 'edit' : 'eye'} />
                        </button>
                        {canWrite && (
                          <button
                            className="btn-icon danger"
                            onClick={() => askDeleteTask(t)}
                            title="Delete task"
                            aria-label="Delete task"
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
        </section>
      )}

      <ProjectFilesSection
        projectId={project.id}
        files={project.files ?? []}
        canWrite={canWrite}
        onChanged={load}
        onAskDelete={askDeleteFile}
      />

      {canWrite && (
        <div style={{ marginTop: 18, display: 'flex', justifyContent: 'flex-end' }}>
          <button className="btn btn-danger" onClick={askDeleteProject}>
            <Icon name="trash" /> Delete Project
          </button>
        </div>
      )}

      {dialog?.type === 'editProject' && (
        <ProjectFormModal
          editing={project}
          defaultDate={project.startDate}
          users={assignableUsers}
          readOnly={!canWrite}
          onClose={close}
          onSaved={load}
        />
      )}
      {dialog?.type === 'task' && (
        <TaskFormModal
          project={project}
          editing={dialog.editing}
          users={assignableUsers}
          readOnly={!canWrite}
          onClose={close}
          onSaved={load}
        />
      )}
      {dialog?.type === 'confirm' && <ConfirmDialog {...dialog} onClose={close} />}
    </>
  )
}
