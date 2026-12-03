import { priorityLabel } from '../../data/workConfig'

const CLASS_BY_PRIORITY = { low: 'badge-gray', medium: 'badge-blue', high: 'badge-red' }

export default function PriorityBadge({ priority }) {
  return <span className={`badge ${CLASS_BY_PRIORITY[priority] || 'badge-gray'}`}>{priorityLabel(priority)}</span>
}
