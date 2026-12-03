import { WORK_STATUSES } from '../../data/workConfig'

// Quick inline status change. Disabled (with a title) when the user only has Read access.
export default function StatusSelect({
  value,
  onChange,
  statuses = WORK_STATUSES,
  disabled = false,
  disabledTitle = '',
}) {
  return (
    <select
      className={`select status-select status-${value}`}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      disabled={disabled}
      title={disabled ? disabledTitle : 'Change status'}
      aria-label="Change status"
    >
      {statuses.map((s) => (
        <option key={s.value} value={s.value}>
          {s.label}
        </option>
      ))}
    </select>
  )
}
