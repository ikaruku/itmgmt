// Status and priority definitions for Daily Activities and Projects.
// `value` must match the backend enums (ActivityStatus, WorkStatus, Priority).

export const ACTIVITY_STATUSES = [
  { value: 'started', label: 'Started' },
  { value: 'in_progress', label: 'In Progress' },
  { value: 'solved', label: 'Solved' },
]

export const WORK_STATUSES = [
  { value: 'accepted', label: 'Accepted' },
  { value: 'started', label: 'Started' },
  { value: 'in_progress', label: 'In Progress' },
  { value: 'completed', label: 'Completed' },
  { value: 'cancelled', label: 'Cancelled' },
]

export const PRIORITIES = [
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
]

export const DEFAULT_PHASES = [
  { name: 'Planning', color: 'teal' },
  { name: 'Execution', color: 'amber' },
  { name: 'Monitoring', color: 'blue' },
  { name: 'Closeout', color: 'pink' },
]

export const PHASE_COLORS = [
  { value: 'teal', label: 'Teal' },
  { value: 'amber', label: 'Amber' },
  { value: 'blue', label: 'Blue' },
  { value: 'pink', label: 'Pink' },
  { value: 'purple', label: 'Purple' },
  { value: 'green', label: 'Green' },
]

export const CATEGORY_COLORS = [
  { value: 'green', label: 'Green' },
  { value: 'teal', label: 'Teal' },
  { value: 'blue', label: 'Blue' },
  { value: 'purple', label: 'Purple' },
  { value: 'amber', label: 'Amber' },
  { value: 'pink', label: 'Pink' },
  { value: 'red', label: 'Red' },
  { value: 'gray', label: 'Gray' },
]

const STATUS_LABELS = Object.fromEntries(
  [...WORK_STATUSES, ...ACTIVITY_STATUSES].map((s) => [s.value, s.label]),
)

export const statusLabel = (value) => STATUS_LABELS[value] ?? value
export const priorityLabel = (value) => PRIORITIES.find((p) => p.value === value)?.label ?? value
