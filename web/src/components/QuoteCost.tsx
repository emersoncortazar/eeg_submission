import { money } from '../format'
import { MONTH_HOURS, quoteMoney, runtimeCost } from '../quote'
import type { Option } from '../types'
import { W } from '../words'

const C = W.sell.cost

export function QuoteCost({ option, hours, onHours }: {
  option: Option
  hours: string
  onHours: (value: string) => void
}) {
  const { per_hour: hourly, per_month: monthly } = option
  const total = hourly === null ? null : runtimeCost(hourly, hours)
  if (hourly === null && monthly === null) return <p>{W.prices.onRequest}</p>
  return (
    <div className="quote-cost">
      <h3>{C.setup} <span className="tag">{C.source}</span></h3>
      {hourly !== null && <p className="cost"><b>{money(hourly, true)}</b> {W.match.perHour}</p>}
      {monthly !== null && <p><strong>{quoteMoney(monthly)}</strong> {C.continuous} <span className="tag">{C.calculated}</span></p>}
      {hourly !== null && (
        <div className="runtime">
          <label htmlFor="quote-hours">{C.hours}</label>
          <div className="row">
            <input id="quote-hours" type="text" inputMode="numeric" value={hours} aria-invalid={total === null}
              aria-describedby="hours-help" onChange={e => onHours(e.target.value)} />
            <button type="button" onClick={() => onHours('160')}>{C.workdays}</button>
            <button type="button" onClick={() => onHours(String(MONTH_HOURS))}>{C.allDay}</button>
          </div>
          <output htmlFor="quote-hours" aria-live="polite">
            {total === null ? <span className="error">{C.invalid}</span> :
              <><b>{quoteMoney(total)}</b> {C.for} {Number(hours)} {Number(hours) === 1 ? C.hour : C.totalHours}</>}
          </output>
          <p className="muted" id="hours-help">{C.hint}</p>
        </div>
      )}
    </div>
  )
}
