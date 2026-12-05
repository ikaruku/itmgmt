// Subnet utilization progress bar.
export default function UsageBar({ used, total = 254 }) {
  const pct = total ? Math.round((used / total) * 100) : 0
  const tone = pct > 90 ? 'hot' : pct > 70 ? 'warn' : ''
  return (
    <div className="inv-usage">
      <div className={`inv-usage-bar ${tone}`} aria-hidden="true">
        <span style={{ width: `${Math.min(100, pct)}%` }} />
      </div>
      <strong>{pct}%</strong>
    </div>
  )
}
