import Icon from '../Icon'
import { periodTitle } from '../../utils/dateHelpers'

// Previous / Today / Next controls plus the period title (e.g. "December 2026").
export default function PeriodNav({ view, cursor, onPrev, onNext, onToday }) {
  return (
    <div className="period-nav">
      <button className="btn-icon" onClick={onPrev} aria-label="Previous period" title="Previous">
        <Icon name="chevronLeft" />
      </button>
      <button className="btn btn-sm" onClick={onToday}>
        Today
      </button>
      <button className="btn-icon" onClick={onNext} aria-label="Next period" title="Next">
        <Icon name="chevronRight" />
      </button>
      <strong className="period-title">{periodTitle(view, cursor)}</strong>
    </div>
  )
}
