import { useMemo } from 'react'
import { WEEKDAY_LABELS, formatLongDay, fromISO, getRange, toISO } from '../../utils/dateHelpers'

const MAX_LANES_MONTH = 3

/*
 * Generic calendar. Used by Daily Activities and Projects.
 *
 * view:        'month' | 'week'
 * cursor:      Date inside the period to show
 * items:       [{ id, title, start: 'YYYY-MM-DD', end: 'YYYY-MM-DD', status, time? }]
 *              Items spanning multiple days render as one continuous bar per week row.
 * onDayClick:  (iso) => void   (omit to disable "click empty day to add")
 * onItemClick: (item) => void
 * onShowMore:  (iso) => void   (called by the "+N more" link in month view)
 *
 * On small screens (<= 768px) CSS hides the grid and shows the agenda list instead.
 */

function buildWeekRows(days, items, limitLanes) {
  const weeks = []
  for (let i = 0; i < days.length; i += 7) {
    const weekDays = days.slice(i, i + 7)
    const weekStart = weekDays[0]
    const weekEnd = weekDays[weekDays.length - 1]

    const segments = []
    for (const item of items) {
      const itemEnd = item.end || item.start
      if (itemEnd < weekStart || item.start > weekEnd) continue
      const segStart = item.start > weekStart ? item.start : weekStart
      const segEnd = itemEnd < weekEnd ? itemEnd : weekEnd
      const startCol = weekDays.indexOf(segStart) + 1
      const endCol = weekDays.indexOf(segEnd) + 1
      if (startCol < 1 || endCol < 1) continue
      segments.push({
        item,
        startCol,
        endCol,
        span: endCol - startCol + 1,
        isStart: item.start >= weekStart,
        isEnd: itemEnd <= weekEnd,
      })
    }

    // Place longer multi-day bars first, then earlier start column.
    segments.sort((a, b) => a.startCol - b.startCol || b.span - a.span || a.item.title.localeCompare(b.item.title))

    const laneEnds = [] // last occupied column for each horizontal lane
    const visible = []
    const hiddenByCol = Array(8).fill(0) // 1-based columns 1..7

    for (const seg of segments) {
      let lane = laneEnds.findIndex((lastCol) => lastCol < seg.startCol)
      if (lane === -1) {
        lane = laneEnds.length
        laneEnds.push(seg.endCol)
      } else {
        laneEnds[lane] = seg.endCol
      }

      if (limitLanes && lane >= MAX_LANES_MONTH) {
        for (let c = seg.startCol; c <= seg.endCol; c += 1) hiddenByCol[c] += 1
      } else {
        visible.push({ ...seg, lane })
      }
    }

    weeks.push({ weekStart, weekDays, visible, hiddenByCol })
  }
  return weeks
}

export default function CalendarView({ view, cursor, items, onDayClick, onItemClick, onShowMore }) {
  const { days } = useMemo(() => getRange(view, cursor), [view, cursor])
  const todayIso = toISO(new Date())
  const currentMonth = cursor.getMonth()

  const weeks = useMemo(
    () => buildWeekRows(days, items, view === 'month'),
    [days, items, view],
  )

  const itemsByDay = useMemo(() => {
    const map = new Map(days.map((d) => [d, []]))
    for (const item of items) {
      const end = item.end || item.start
      for (const d of days) {
        if (d >= item.start && d <= end) map.get(d).push(item)
      }
    }
    return map
  }, [days, items])

  const agendaDays = days.filter((d) => itemsByDay.get(d).length > 0)

  return (
    <div className={`calendar view-${view}`}>
      <div className="cal-grid" role="grid" aria-label="Calendar">
        <div className="cal-head" role="row">
          {WEEKDAY_LABELS.map((w) => (
            <div key={w} role="columnheader">
              {w}
            </div>
          ))}
        </div>

        <div className="cal-weeks">
          {weeks.map((week) => {
            const hasMoreRow = week.hiddenByCol.some((n) => n > 0)
            const moreRowIndex = MAX_LANES_MONTH + 1
            return (
              <div key={week.weekStart} className="cal-week" role="row">
                <div className="cal-week-bg">
                  {week.weekDays.map((iso) => {
                    const date = fromISO(iso)
                    const outside = view === 'month' && date.getMonth() !== currentMonth
                    return (
                      <div
                        key={iso}
                        role="gridcell"
                        className={`cal-cell ${outside ? 'outside' : ''} ${iso === todayIso ? 'today' : ''} ${
                          onDayClick ? 'clickable' : ''
                        }`}
                        onClick={onDayClick ? () => onDayClick(iso) : undefined}
                        title={onDayClick ? `Add on ${formatLongDay(iso)}` : undefined}
                      >
                        <span className="cal-daynum">{date.getDate()}</span>
                      </div>
                    )
                  })}
                </div>

                <div className="cal-week-events">
                  {week.visible.map((seg) => {
                    const { item, startCol, endCol, isStart, isEnd, lane } = seg
                    return (
                      <button
                        key={`${item.id}-${startCol}`}
                        type="button"
                        className={`cal-item cal-bar ${
                          item.color ? `color-${item.color}` : `status-${item.status}`
                        } ${isStart ? 'is-start' : ''} ${
                          isEnd ? 'is-end' : ''
                        }`}
                        style={{ gridColumn: `${startCol} / ${endCol + 1}`, gridRow: lane + 1 }}
                        onClick={(e) => {
                          e.stopPropagation()
                          onItemClick?.(item)
                        }}
                        title={item.title}
                      >
                        {isStart && item.time ? <small>{item.time}</small> : null}
                        <span>{item.title}</span>
                      </button>
                    )
                  })}

                  {hasMoreRow &&
                    week.weekDays.map((iso, idx) => {
                      const count = week.hiddenByCol[idx + 1]
                      if (!count) return null
                      return (
                        <button
                          key={`more-${iso}`}
                          type="button"
                          className="cal-more"
                          style={{ gridColumn: `${idx + 1} / ${idx + 2}`, gridRow: moreRowIndex }}
                          onClick={(e) => {
                            e.stopPropagation()
                            onShowMore?.(iso)
                          }}
                        >
                          +{count} more
                        </button>
                      )
                    })}
                </div>
              </div>
            )
          })}
        </div>
      </div>

      {/* Agenda list: replaces the grid on small screens */}
      <div className="cal-agenda">
        {agendaDays.length === 0 ? (
          <div className="empty">
            <p>Nothing scheduled in this period.</p>
          </div>
        ) : (
          agendaDays.map((iso) => (
            <div key={iso} className={`agenda-day ${iso === todayIso ? 'today' : ''}`}>
              <h4>{formatLongDay(iso)}</h4>
              {itemsByDay.get(iso).map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={`cal-item is-start is-end ${
                    item.color ? `color-${item.color}` : `status-${item.status}`
                  }`}
                  onClick={() => onItemClick?.(item)}
                  title={item.title}
                >
                  {iso === item.start && item.time ? <small>{item.time}</small> : null}
                  <span>{item.title}</span>
                </button>
              ))}
            </div>
          ))
        )}
      </div>
    </div>
  )
}
