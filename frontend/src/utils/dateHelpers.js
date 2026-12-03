// Date helpers for the calendar. All dates are local 'YYYY-MM-DD' strings or local Date objects.
// Weeks start on Monday.

const pad = (n) => String(n).padStart(2, '0')

export const toISO = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`

export const fromISO = (iso) => {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n)

export const startOfWeek = (d) => addDays(d, -((d.getDay() + 6) % 7))

export const WEEKDAY_LABELS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

const monthFmt = new Intl.DateTimeFormat('en-US', { month: 'long', year: 'numeric' })
const dayFmt = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric' })
const longDayFmt = new Intl.DateTimeFormat('en-US', { weekday: 'long', month: 'long', day: 'numeric' })

export const formatDay = (iso) => dayFmt.format(fromISO(iso))
export const formatLongDay = (iso) => longDayFmt.format(fromISO(iso))

/**
 * Visible date range for a view.
 * view: 'month' (calendar grid), 'week', or 'list' (calendar month only, no grid padding).
 * Returns { from, to, days } where `days` is an array of ISO strings.
 */
export function getRange(view, cursor) {
  let start
  let end
  if (view === 'week') {
    start = startOfWeek(cursor)
    end = addDays(start, 6)
  } else if (view === 'list') {
    start = new Date(cursor.getFullYear(), cursor.getMonth(), 1)
    end = new Date(cursor.getFullYear(), cursor.getMonth() + 1, 0)
  } else {
    const first = new Date(cursor.getFullYear(), cursor.getMonth(), 1)
    const last = new Date(cursor.getFullYear(), cursor.getMonth() + 1, 0)
    start = startOfWeek(first)
    end = addDays(startOfWeek(last), 6)
  }
  const days = []
  for (let d = start; d <= end; d = addDays(d, 1)) days.push(toISO(d))
  return { from: toISO(start), to: toISO(end), days }
}

// Move the cursor one period back (-1) or forward (+1).
export function shiftCursor(view, cursor, direction) {
  if (view === 'week') return addDays(cursor, 7 * direction)
  return new Date(cursor.getFullYear(), cursor.getMonth() + direction, 1)
}

export function periodTitle(view, cursor) {
  if (view === 'week') {
    const start = startOfWeek(cursor)
    const end = addDays(start, 6)
    return `${dayFmt.format(start)} - ${dayFmt.format(end)}, ${end.getFullYear()}`
  }
  return monthFmt.format(cursor)
}
