// Asset Inventory constants. Keep in sync with backend/app/models/inventory.py.

export const TX_TYPES = [
  { value: 'purchase', label: 'Purchase' },
  { value: 'transfer', label: 'Transfer' },
  { value: 'return', label: 'Return' },
]

// Only these transaction types accept file attachments.
export const TX_TYPES_WITH_FILES = ['purchase', 'transfer', 'return']

export const txLabel = (value) => TX_TYPES.find((t) => t.value === value)?.label || value

export const FIELD_TYPES = [
  { value: 'text', label: 'Text' },
  { value: 'number', label: 'Number' },
  { value: 'select', label: 'Select (choices)' },
  { value: 'date', label: 'Date' },
]

export const READ_ONLY_TITLE = 'You have Read-only access to this module'

export function formatBytes(bytes) {
  if (!bytes) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

// "16 GB" / "i5" / "" for one dynamic value.
export function formatFieldValue(field, value) {
  if (value === undefined || value === null || value === '') return ''
  return field.unit ? `${value} ${field.unit}` : String(value)
}
