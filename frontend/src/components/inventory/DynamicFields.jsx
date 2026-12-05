// Renders inputs for the active dynamic fields of the selected category.
export default function DynamicFields({ fields = [], values = {}, onChange, disabled = false }) {
  if (!fields.length) return null

  const setField = (key, value) => {
    onChange({ ...values, [key]: value })
  }

  return (
    <div style={{ marginTop: 14, paddingTop: 14, borderTop: '1px solid var(--border)' }}>
      <div style={{ marginBottom: 10 }}>
        <strong>Category Specifications</strong>
      </div>
      <div className="form-row">
        {fields.map((f) => {
          const id = `dyn-${f.key}`
          const val = values[f.key] ?? ''
          const label = f.unit ? `${f.label} (${f.unit})` : f.label
          return (
            <div key={f.key} className="field">
              <label htmlFor={id}>
                {label}
                {f.is_required ? ' *' : ''}
              </label>
              {f.field_type === 'select' ? (
                <select
                  id={id}
                  className="select"
                  value={val}
                  disabled={disabled}
                  onChange={(e) => setField(f.key, e.target.value)}
                >
                  <option value="">— Select —</option>
                  {(f.options || []).map((opt) => (
                    <option key={opt} value={opt}>
                      {opt}
                    </option>
                  ))}
                </select>
              ) : (
                <input
                  id={id}
                  type={f.field_type === 'number' ? 'number' : f.field_type === 'date' ? 'date' : 'text'}
                  step={f.field_type === 'number' ? 'any' : undefined}
                  className="input"
                  value={val}
                  disabled={disabled}
                  onChange={(e) => setField(f.key, e.target.value)}
                />
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
