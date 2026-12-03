import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useApp } from '../store/AppContext'
import { changeProjectStatus, exportProjectsExcel, fetchProjects, removeProject } from '../api/projects'
import { WORK_STATUSES } from '../data/workConfig'
import { formatDay, fromISO, getRange, shiftCursor, toISO } from '../utils/dateHelpers'
import Avatar from '../components/Avatar'
import ConfirmDialog from '../components/ConfirmDialog'
import Icon from '../components/Icon'
import CalendarView from '../components/activity/CalendarView'
import ExportReportModal from '../components/activity/ExportReportModal'
import PeriodNav from '../components/activity/PeriodNav'
import PriorityBadge from '../components/activity/PriorityBadge'
import ProjectFormModal from '../components/activity/ProjectFormModal'
import StatusBadge from '../components/activity/StatusBadge'
import StatusSelect from '../components/activity/StatusSelect'
import { useAssignableUsers } from '../components/activity/UserSelect'
import ViewToggle from '../components/activity/ViewToggle'

const VIEW_OPTIONS = [
  { value: 'calendar', label: 'Calendar' },
  { value: 'list', label: 'List' },
]
const CALENDAR_MODES = [
  { value: 'month', label: 'Month' },
  { value: 'week', label: 'Week' },
]
const READ_ONLY_TITLE = 'You have Read-only access to this module'

export default function Projects() {
  const navigate = useNavigate()
  const { user, can, toast, projectVersion } = useApp()
  const canWrite = can('projects', 'write')
  const assignableUsers = useAssignableUsers()

  const [view, setView] = useState('calendar')
  const [mode, setMode] = useState('month')
  const [cursor, setCursor] = useState(() => new Date())
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')

  const [query, setQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [mineOnly, setMineOnly] = useState(false)
  const [dialog, setDialog] = useState(null)

  // Calendar loads projects overlapping the visible range. List loads every project.
  const { from, to } = useMemo(() => getRange(mode, cursor), [mode, cursor])

  const load = useCallback(async () => {
    const res = view === 'calendar' ? await fetchProjects(from, to) : await fetchProjects()
    if (res.ok) {
      setItems(res.items)
      setLoadError('')
    } else {
      setLoadError(res.error)
    }
    setLoading(false)
  }, [view, from, to])

  // Reload on period/view change and when the server announces a project change (realtime).
  useEffect(() => {
    load()
  }, [load, projectVersion])

  const isMine = useCallback(
    (p) => p.owner?.id === user.id || p.members.some((m) => m.id === user.id),
    [user.id],
  )

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return items.filter((p) => {
      if (statusFilter !== 'all' && p.status !== statusFilter) return false
      if (mineOnly && !isMine(p)) return false
      if (!q) return true
      return [p.code, p.name, p.description, p.owner?.fullName].some((v) => (v || '').toLowerCase().includes(q))
    })
  }, [items, query, statusFilter, mineOnly, isMine])

  // A project is shown on every calendar day between its start and due date.
  const calendarItems = useMemo(
    () =>
      filtered.map((p) => ({
        id: p.id,
        title: `${p.code} ${p.name}`,
        start: p.startDate,
        end: p.dueDate,
        status: p.status,
        raw: p,
      })),
    [filtered],
  )

  const close = () => setDialog(null)
  const openForm = (editing, defaultDate) => setDialog({ type: 'form', editing, defaultDate })

  const changeStatus = async (p, status) => {
    const res = await changeProjectStatus(p.id, status)
    if (!res.ok) return toast(res.error, 'error')
    toast('Status updated.')
    load()
  }

  const askDelete = (p) =>
    setDialog({
      type: 'confirm',
      title: 'Delete project?',
      message: `${p.code} "${p.name}" will be permanently deleted. Linked daily activities are kept but will no longer belong to a project.`,
      confirmLabel: 'Delete',
      danger: true,
      onConfirm: async () => {
        const res = await removeProject(p.id)
        if (!res.ok) {
          toast(res.error, 'error')
          return false
        }
        toast('Project deleted.')
        load()
        return true
      },
    })

  const move = (dir) => setCursor((c) => shiftCursor(mode, c, dir))
  const showWeekOf = (iso) => {
    setCursor(fromISO(iso))
    setMode('week')
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Projects</h1>
          <p>Manage projects with owners and stage timelines. Switch between list and calendar views.</p>
        </div>
        <div className="page-actions">
          <button className="btn" onClick={() => setDialog({ type: 'export' })}>
            <Icon name="download" /> Export Excel
          </button>
          <button
            className="btn btn-primary"
            disabled={!canWrite}
            onClick={() => openForm(null, toISO(new Date()))}
            title={canWrite ? '' : READ_ONLY_TITLE}
          >
            <Icon name="plus" /> Add Project
          </button>
        </div>
      </div>

      {!canWrite && (
        <div className="notice warn">
          <Icon name="info" />
          <span>Your access level for this module is Read, so data is view-only.</span>
        </div>
      )}
      {loadError && (
        <div className="notice error" role="alert">
          <Icon name="alert" /> {loadError}
        </div>
      )}

      <section className="card" style={{ overflow: 'hidden' }}>
        <div className="toolbar">
          {view === 'calendar' ? (
            <PeriodNav view={mode} cursor={cursor} onPrev={() => move(-1)} onNext={() => move(1)} onToday={() => setCursor(new Date())} />
          ) : (
            <strong>All projects</strong>
          )}
          <div className="toolbar-end">
            {view === 'calendar' && (
              <ViewToggle options={CALENDAR_MODES} value={mode} onChange={setMode} label="Calendar mode" />
            )}
            <ViewToggle options={VIEW_OPTIONS} value={view} onChange={setView} label="View" />
          </div>
        </div>
        <div className="toolbar">
          <div className="input-icon">
            <Icon name="search" />
            <input
              className="input"
              placeholder="Search code, name, or owner..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              aria-label="Search projects"
            />
          </div>
          <select className="select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Filter status">
            <option value="all">All statuses</option>
            {WORK_STATUSES.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
          <label className="switch">
            <input type="checkbox" checked={mineOnly} onChange={(e) => setMineOnly(e.target.checked)} />
            <span className="track" />
            My projects
          </label>
          <span className="count">{filtered.length} projects</span>
        </div>

        {loading ? (
          <div className="empty">
            <p>Loading projects...</p>
          </div>
        ) : view === 'calendar' ? (
          <CalendarView
            view={mode}
            cursor={cursor}
            items={calendarItems}
            onDayClick={canWrite ? (iso) => openForm(null, iso) : undefined}
            onItemClick={(item) => navigate(`/activity/projects/${item.id}`)}
            onShowMore={showWeekOf}
          />
        ) : filtered.length === 0 ? (
          <div className="empty">
            <Icon name="layers" />
            <p>No projects found.</p>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Project</th>
                  <th>Timeline</th>
                  <th>Owner</th>
                  <th>Stage Assignees</th>
                  <th>Priority</th>
                  <th>Status</th>
                  <th style={{ textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((p) => (
                  <tr key={p.id}>
                    <td className="cell-main" data-label="Project">
                      <Link to={`/activity/projects/${p.id}`} className="table-link">
                        <strong>{p.name}</strong>
                      </Link>
                      <small className="cell-note">{p.code}</small>
                    </td>
                    <td data-label="Timeline">
                      {formatDay(p.startDate)} - {formatDay(p.dueDate)}
                    </td>
                    <td data-label="Owner">
                      {p.owner ? (
                        <div className="cell-user">
                          <Avatar name={p.owner.fullName} size="sm" />
                          <span>{p.owner.fullName}</span>
                        </div>
                      ) : (
                        <span className="badge badge-gray">No owner</span>
                      )}
                    </td>
                    <td data-label="Stage Assignees">
                      <span className="badge badge-gray" title={p.members.map((m) => m.fullName).join(', ')}>
                        {p.members.length} assigned
                      </span>
                    </td>
                    <td data-label="Priority">
                      <PriorityBadge priority={p.priority} />
                    </td>
                    <td data-label="Status">
                      {canWrite ? (
                        <StatusSelect value={p.status} onChange={(s) => changeStatus(p, s)} />
                      ) : (
                        <StatusBadge status={p.status} />
                      )}
                    </td>
                    <td className="cell-actions" data-label="Actions">
                      <div className="row-actions">
                        <Link
                          className="btn-icon"
                          to={`/activity/projects/${p.id}`}
                          title="Open timeline summary"
                          aria-label="Open timeline summary"
                        >
                          <Icon name="eye" />
                        </Link>
                        {canWrite && (
                          <button
                            className="btn-icon"
                            onClick={() => openForm(p)}
                            title="Edit project"
                            aria-label="Edit project"
                          >
                            <Icon name="edit" />
                          </button>
                        )}
                        {canWrite && (
                          <button className="btn-icon danger" onClick={() => askDelete(p)} title="Delete" aria-label="Delete">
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

      <p className="legend" aria-label="Status legend">
        {WORK_STATUSES.map((s) => (
          <StatusBadge key={s.value} status={s.value} />
        ))}
      </p>

      {dialog?.type === 'form' && (
        <ProjectFormModal
          editing={dialog.editing}
          defaultDate={dialog.defaultDate}
          users={assignableUsers}
          readOnly={!canWrite}
          onClose={close}
          onSaved={load}
        />
      )}
      {dialog?.type === 'export' && (
        <ExportReportModal
          title="Export Projects"
          defaultFrom={view === 'calendar' ? from : ''}
          defaultTo={view === 'calendar' ? to : ''}
          hasActiveFilters={Boolean(query.trim() || statusFilter !== 'all' || mineOnly)}
          onExport={({ from: exFrom, to: exTo, applyFilters }) =>
            exportProjectsExcel({
              from: exFrom,
              to: exTo,
              status: applyFilters ? statusFilter : undefined,
              participantId: applyFilters && mineOnly ? user.id : undefined,
              search: applyFilters ? query : undefined,
            })
          }
          onClose={close}
        />
      )}
      {dialog?.type === 'confirm' && <ConfirmDialog {...dialog} onClose={close} />}
    </>
  )
}
