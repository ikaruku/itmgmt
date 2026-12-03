import { useMemo } from 'react'
import { addDays, formatDay, fromISO, toISO } from '../../utils/dateHelpers'
import { statusLabel } from '../../data/workConfig'

const DAY_INITIALS = ['S', 'M', 'T', 'W', 'T', 'F', 'S']

/*
 * Gantt-style timeline grouped by stage/phase (matches the reference summary layout).
 * Built with CSS Grid only (no external chart libraries).
 */
export default function ProjectGantt({ project, tasks, onTaskClick }) {
  const { days, weekGroups, todayIndex } = useMemo(() => {
    let minIso = project.startDate
    let maxIso = project.dueDate
    for (const t of tasks) {
      if (t.startDate < minIso) minIso = t.startDate
      if (t.dueDate > maxIso) maxIso = t.dueDate
    }

    const start = fromISO(minIso)
    const end = fromISO(maxIso)
    const list = []
    for (let d = start; d <= end; d = addDays(d, 1)) {
      list.push({
        iso: toISO(d),
        dayNum: d.getDate(),
        letter: DAY_INITIALS[d.getDay()],
        dayOfWeek: d.getDay(),
      })
    }

    // Group consecutive days into weekly header bands (starting each Monday or at range start).
    const groups = []
    let span = 0
    let startLabel = list.length ? formatDay(list[0].iso) : ''
    list.forEach((d, idx) => {
      if (idx > 0 && d.dayOfWeek === 1) {
        groups.push({ label: startLabel, span })
        span = 1
        startLabel = formatDay(d.iso)
      } else {
        span += 1
      }
    })
    if (span > 0) groups.push({ label: startLabel, span })

    const todayIso = toISO(new Date())
    return {
      days: list,
      weekGroups: groups,
      todayIndex: list.findIndex((d) => d.iso === todayIso),
    }
  }, [project.startDate, project.dueDate, tasks])

  const phases = useMemo(() => {
    const map = new Map()
    for (const task of tasks) {
      const key = task.phase.trim().toLowerCase()
      if (!map.has(key)) {
        map.set(key, { name: task.phase, color: task.phaseColor || 'teal', items: [] })
      }
      map.get(key).items.push(task)
    }
    return [...map.values()]
  }, [tasks])

  if (tasks.length === 0) return null

  const dayIndexByIso = new Map(days.map((d, i) => [d.iso, i]))
  const colWidth = days.length <= 21 ? 34 : days.length <= 45 ? 28 : 24
  const templateCols = `repeat(${days.length}, minmax(${colWidth}px, 1fr))`

  return (
    <div className="gantt-wrap">
      <div className="gantt-scroll">
        <div className="gantt" style={{ '--gantt-days': days.length }}>
          {/* Timeline Header */}
          <div className="gantt-row gantt-head">
            <div className="gantt-label gantt-head-corner">Stages &amp; Tasks</div>
            <div className="gantt-track-head">
              <div className="gantt-weeks" style={{ gridTemplateColumns: templateCols }}>
                {weekGroups.map((wg, idx) => (
                  <div key={`${wg.label}-${idx}`} style={{ gridColumn: `span ${wg.span}` }}>
                    {wg.label}
                  </div>
                ))}
              </div>
              <div className="gantt-days" style={{ gridTemplateColumns: templateCols }}>
                {days.map((d, idx) => (
                  <div
                    key={d.iso}
                    className={idx === todayIndex ? 'today' : ''}
                    title={`${formatDay(d.iso)} (${d.iso})`}
                  >
                    {d.letter}
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Grouped Phases and Task Bars */}
          {phases.map((group) => (
            <div key={group.name} className={`gantt-phase-group phase-${group.color}`}>
              <div className="gantt-row gantt-phase-row">
                <div className="gantt-label gantt-phase-title">{group.name}</div>
                <div className="gantt-track" style={{ gridTemplateColumns: templateCols }}>
                  <div className="gantt-grid-cells" style={{ gridTemplateColumns: templateCols }}>
                    {days.map((d, idx) => (
                      <span key={d.iso} className={`gantt-vcell ${idx === todayIndex ? 'today' : ''}`} />
                    ))}
                  </div>
                </div>
              </div>

              {group.items.map((task) => {
                const startCol = (dayIndexByIso.get(task.startDate) ?? 0) + 1
                const endCol = (dayIndexByIso.get(task.dueDate) ?? days.length - 1) + 1
                const barLabel = `${task.title} (${formatDay(task.startDate)} - ${formatDay(task.dueDate)}) · ${statusLabel(task.status)}`
                return (
                  <div key={task.id} className="gantt-row gantt-task-row">
                    <button
                      type="button"
                      className="gantt-label gantt-task-name"
                      onClick={() => onTaskClick?.(task)}
                      title={barLabel}
                    >
                      <span className={task.status === 'cancelled' ? 'strike' : ''}>{task.title}</span>
                    </button>
                    <div className="gantt-track" style={{ gridTemplateColumns: templateCols }}>
                      <div className="gantt-grid-cells" style={{ gridTemplateColumns: templateCols }}>
                        {days.map((d, idx) => (
                          <span key={d.iso} className={`gantt-vcell ${idx === todayIndex ? 'today' : ''}`} />
                        ))}
                      </div>
                      <button
                        type="button"
                        className={`gantt-bar phase-${task.phaseColor || group.color} status-${task.status}`}
                        style={{ gridColumn: `${startCol} / ${endCol + 1}` }}
                        onClick={() => onTaskClick?.(task)}
                        title={barLabel}
                      >
                        <span className="sr-only">{barLabel}</span>
                      </button>
                    </div>
                  </div>
                )
              })}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
