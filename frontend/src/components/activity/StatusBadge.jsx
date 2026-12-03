import { statusLabel } from '../../data/workConfig'

// Colors come from CSS classes `.status-<value>` in global.css (theme aware).
export default function StatusBadge({ status }) {
  return (
    <span className={`badge status-badge status-${status}`}>
      <i className="dot" /> {statusLabel(status)}
    </span>
  )
}
