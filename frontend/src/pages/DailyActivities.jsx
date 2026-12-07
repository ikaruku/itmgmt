import { useCallback, useEffect, useMemo, useState } from 'react'
import { useApp } from '../store/AppContext'
import {
  changeActivityStatus,
  exportActivitiesExcel,
  fetchActivities,
  fetchActivityCategories,
  removeActivity,
} from '../api/activities'
import { ACTIVITY_STATUSES } from '../data/workConfig'
import { formatDay, fromISO, getRange, shiftCursor, toISO } from '../utils/dateHelpers'
import Avatar from '../components/Avatar'
import ConfirmDialog from '../components/ConfirmDialog'
import Icon from '../components/Icon'
import ActivityCategoriesModal from '../components/activity/ActivityCategoriesModal'
import ActivityFormModal from '../components/activity/ActivityFormModal'
import CalendarView from '../components/activity/CalendarView'
import ExportReportModal from '../components/activity/ExportReportModal'
import PeriodNav from '../components/activity/PeriodNav'
import PriorityBadge from '../components/activity/PriorityBadge'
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

const timeLabel = (a) => (a.startTime ? (a.endTime ? `${a.startTime}-${a.endTime}` : a.startTime) : '')

export default function DailyActivities() {
  const { user, can, toast, activityVersion } = useApp()
  const canWrite = can('daily_activities', 'write')
  const assignableUsers = useAssignableUsers()

  const [view, setView] = useState('calendar') // 'calendar' | 'list'
  const [mode, setMode] = useState('month') // calendar mode: 'month' | 'week'
  const [cursor, setCursor] = useState(() => new Date())
  const [items, setItems] = useState([])
  const [categories, setCategories] = useState([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')

  const [query, setQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [categoryFilter, setCategoryFilter] = useState('all')
  const [mineOnly, setMineOnly] = useState(false)
  const [dialog, setDialog] = useState(null) // { type: 'form' | 'categories' | 'export' | 'confirm', ... }

  // List view shows the calendar month; calendar view shows the grid for its mode.
  const rangeView = view === 'list' ? 'list' : mode
  const { from, to } = useMemo(() => getRange(rangeView, cursor), [rangeView, cursor])

  const load = useCallback(async () => {
    const res = await fetchActivities(from, to)
    if (res.ok) {
      setItems(res.items)
      setLoadError('')
    } else {
      setLoadError(res.error)
    }
    setLoading(false)
  }, [from, to])

  const loadCategories = useCallback(async () => {
    const res = await fetchActivityCategories()
    if (res.ok) setCategories(res.items)
  }, [])

  // Reload when the period changes or the server announces an activity change (realtime).
  useEffect(() => {
    load()
    loadCategories()
  }, [load, loadCategories, activityVersion])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return items.filter((a) => {
      if (statusFilter !== 'all' && a.status !== statusFilter) return false
      if (categoryFilter !== 'all' && String(a.category?.id ?? '') !== categoryFilter) return false
      if (mineOnly && a.assignee?.id !== user.id) return false
      if (!q) return true
      return [a.title, a.description, a.assignee?.fullName, a.category?.name].some((v) =>
        (v || '').toLowerCase().includes(q),
      )
    })
  }, [items, query, statusFilter, categoryFilter, mineOnly, user.id])

  const calendarItems = useMemo(
    () =>
      filtered.map((a) => ({
        id: a.id,
        title: a.title,
        start: a.date,
        end: a.date,
        status: a.status,
        color: a.category?.color || 'gray',
        time: a.startTime,
        raw: a,
      })),
    [filtered],
  )

  const close = () => setDialog(null)
  const openForm = (editing, defaultDate) => setDialog({ type: 'form', editing, defaultDate })

  const changeStatus = async (a, status) => {
    const res = await changeActivityStatus(a.id, status)
    if (!res.ok) return toast(res.error, 'error')
    toast('Status updated.')
    load()
  }

  const askDelete = (a) =>
    setDialog({
      type: 'confirm',
      title: 'Delete activity?',
      message: `"${a.title}" will be permanently deleted. This action cannot be undone.`,
      confirmLabel: 'Delete',
      danger: true,
      onConfirm: async () => {
        const res = await removeActivity(a.id)
        if (!res.ok) {
          toast(res.error, 'error')
          return false
        }
        toast('Activity deleted.')
        load()
        return true
      },
    })

  const goToday = () => setCursor(new Date())
  const move = (dir) => setCursor((c) => shiftCursor(rangeView, c, dir))
  const showWeekOf = (iso) => {
    setCursor(fromISO(iso))
    setMode('week')
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Daily Activities</h1>
          <p>Plan, assign, and track daily work. Switch between list and calendar views.</p>
        </div>
        <div className="page-actions">
          <button className="btn" onClick={() => setDialog({ type: 'export' })}>
            <Icon name="download" /> Export Excel
          </button>
          <button className="btn" onClick={() => setDialog({ type: 'categories' })}>
            <Icon name="layers" /> Categories
          </button>
          <button
            className="btn btn-primary"
            disabled={!canWrite}
            onClick={() => openForm(null, toISO(new Date()))}
            title={canWrite ? '' : READ_ONLY_TITLE}
          >
            <Icon name="plus" /> Add Activity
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
          <PeriodNav
            view={rangeView}
            cursor={cursor}
            onPrev={() => move(-1)}
            onNext={() => move(1)}
            onToday={goToday}
          />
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
              placeholder="Search title, description, or assignee..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              aria-label="Search activities"
            />
          </div>
          <select
            className="select"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter status"
          >
            <option value="all">All statuses</option>
            {ACTIVITY_STATUSES.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
          <select
            className="select"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            aria-label="Filter category"
          >
            <option value="all">All categories</option>
            {categories.map((c) => (
              <option key={c.id} value={String(c.id)}>
                {c.name}
              </option>
            ))}
          </select>
          <label className="switch">
            <input type="checkbox" checked={mineOnly} onChange={(e) => setMineOnly(e.target.checked)} />
            <span className="track" />
            My activities
          </label>
          <span className="count">{filtered.length} activities</span>
        </div>

        {loading ? (
          <div className="empty">
            <p>Loading activities...</p>
          </div>
        ) : view === 'calendar' ? (
          <CalendarView
            view={mode}
            cursor={cursor}
            items={calendarItems}
            onDayClick={canWrite ? (iso) => openForm(null, iso) : undefined}
            onItemClick={(item) => openForm(item.raw)}
            onShowMore={showWeekOf}
          />
        ) : filtered.length === 0 ? (
          <div className="empty">
            <Icon name="calendar" />
            <p>No activities found for this period.</p>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Activity</th>
                  <th>Category</th>
                  <th>Date</th>
                  <th>Assignee</th>
                  <th>Priority</th>
                  <th>Status</th>
                  <th style={{ textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((a) => (
                  <tr key={a.id}>
                    <td className="cell-main" data-label="Activity">
                      <strong>{a.title}</strong>
                      {a.description && <small className="cell-note">{a.description}</small>}
                    </td>
                    <td data-label="Category">
                      {a.category ? (
                        <span className={`badge category-badge color-${a.category.color || 'green'}`}>
                          <i className="dot" /> {a.category.name}
                        </span>
                      ) : (
                        <span className="muted">—</span>
                      )}
                    </td>
                    <td data-label="Date">
                      {formatDay(a.date)}
                      {timeLabel(a) && <small className="cell-note">{timeLabel(a)}</small>}
                    </td>
                    <td data-label="Assignee">
                      {a.assignee ? (
                        <div className="cell-user">
                          <Avatar name={a.assignee.fullName} size="sm" />
                          <span>{a.assignee.fullName}</span>
                        </div>
                      ) : (
                        <span className="badge badge-gray">Unassigned</span>
                      )}
                    </td>
                    <td data-label="Priority">
                      <PriorityBadge priority={a.priority} />
                    </td>
                    <td data-label="Status">
                      {canWrite ? (
                        <StatusSelect
                          value={a.status}
                          statuses={ACTIVITY_STATUSES}
                          onChange={(s) => changeStatus(a, s)}
                        />
                      ) : (
                        <StatusBadge status={a.status} />
                      )}
                    </td>
                    <td className="cell-actions" data-label="Actions">
                      <div className="row-actions">
                        <button
                          className="btn-icon"
                          onClick={() => openForm(a)}
                          title={canWrite ? 'Edit activity' : 'View details'}
                          aria-label={canWrite ? 'Edit activity' : 'View details'}
                        >
                          <Icon name={canWrite ? 'edit' : 'eye'} />
                        </button>
                        {canWrite && (
                          <button
                            className="btn-icon danger"
                            onClick={() => askDelete(a)}
                            title="Delete"
                            aria-label="Delete"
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
        )}
      </section>

      <p className="legend" aria-label="Category legend">
        {categories.map((c) => (
          <span key={c.id} className={`badge category-badge color-${c.color || 'green'}`}>
            <i className="dot" /> {c.name}
          </span>
        ))}
        {filtered.some((a) => !a.category) && (
          <span className="badge category-badge color-gray">
            <i className="dot" /> Uncategorized
          </span>
        )}
      </p>

      {dialog?.type === 'form' && (
        <ActivityFormModal
          editing={dialog.editing}
          defaultDate={dialog.defaultDate}
          users={assignableUsers}
          categories={categories}
          readOnly={!canWrite}
          onClose={close}
          onSaved={() => {
            load()
            loadCategories()
          }}
        />
      )}
      {dialog?.type === 'categories' && (
        <ActivityCategoriesModal
          categories={categories}
          readOnly={!canWrite}
          onClose={close}
          onSaved={() => {
            loadCategories()
            load()
          }}
        />
      )}
      {dialog?.type === 'export' && (
        <ExportReportModal
          title="Export Daily Activities"
          defaultFrom={from}
          defaultTo={to}
          hasActiveFilters={Boolean(query.trim() || statusFilter !== 'all' || categoryFilter !== 'all' || mineOnly)}
          onExport={({ from: exFrom, to: exTo, applyFilters }) =>
            exportActivitiesExcel({
              from: exFrom,
              to: exTo,
              status: applyFilters ? statusFilter : undefined,
              categoryId: applyFilters ? categoryFilter : undefined,
              assigneeId: applyFilters && mineOnly ? user.id : undefined,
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
