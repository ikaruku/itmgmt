import { useMemo, useState } from 'react'
import Icon from '../Icon'

function compareValues(a, b, type) {
  if (a === b) return 0
  if (a === null || a === undefined || a === '') return 1
  if (b === null || b === undefined || b === '') return -1
  if (type === 'num') return Number(a) - Number(b)
  if (type === 'ip') {
    const pa = String(a).split('.').map(Number)
    const pb = String(b).split('.').map(Number)
    for (let i = 0; i < 4; i++) {
      if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) - (pb[i] || 0)
    }
    return 0
  }
  return String(a).localeCompare(String(b), undefined, { numeric: true, sensitivity: 'base' })
}

// Client-side table sort state and sorted row memo.
export function useSort(rows, columns, defaultKey = '') {
  const [sort, setSort] = useState({ key: defaultKey, dir: 'asc' })

  const toggle = (key) => {
    setSort((prev) =>
      prev.key === key
        ? { key, dir: prev.dir === 'asc' ? 'desc' : 'asc' }
        : { key, dir: 'asc' },
    )
  }

  const sorted = useMemo(() => {
    if (!sort.key) return rows
    const col = columns.find((c) => c.key === sort.key)
    if (!col) return rows
    const getVal = col.val || ((r) => r[col.key])
    const factor = sort.dir === 'asc' ? 1 : -1
    return [...rows].sort((ra, rb) => factor * compareValues(getVal(ra), getVal(rb), col.type))
  }, [rows, columns, sort])

  return { sort, toggle, sorted }
}

// Sortable table header cell.
export function SortTh({ col, sort, onSort }) {
  const active = sort.key === col.key
  return (
    <th className={col.cls || ''}>
      <button type="button" className="inv-sort-btn" onClick={() => onSort(col.key)}>
        <span>{col.label}</span>
        {active && <Icon name={sort.dir === 'asc' ? 'arrowUp' : 'arrowDown'} />}
      </button>
    </th>
  )
}
