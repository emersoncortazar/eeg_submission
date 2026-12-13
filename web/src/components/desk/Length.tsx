// How long a deal runs, in minutes, hours, days or weeks. The server takes whole periods; see ../../duration.ts.
import { useId } from 'react'
import { maxAmount, spoken, stepFor, toPeriods, unitsFor } from '../../duration'
import type { Unit } from '../../duration'
import { W } from '../../words'

const S = W.desk.seller

export function Length({ amount, unit, periodMinutes, onChange }: {
  amount: number; unit: Unit; periodMinutes: number; onChange: (amount: number, unit: Unit) => void
}) {
  const id = useId()
  const units = unitsFor(periodMinutes)
  const max = maxAmount(unit, periodMinutes)
  const periods = toPeriods(amount, unit, periodMinutes)
  return (
    <div className="length">
      <span className="field-name" id={id}>{S.length}</span>
      <div className="length-row" role="group" aria-labelledby={id}>
        <input type="number" inputMode="numeric" required aria-label={S.length} min={stepFor(unit, periodMinutes)} max={max}
          step={stepFor(unit, periodMinutes)} value={amount} onChange={e => onChange(+e.target.value, unit)} />
        <select aria-label={S.unitLabel} value={unit} onChange={e => {
          const next = e.target.value as Unit
          onChange(Math.min(amount, maxAmount(next, periodMinutes)) || 1, next)
        }}>
          {units.map(u => <option key={u} value={u}>{S.units[u]}</option>)}
        </select>
      </div>
      <span className="muted small">{S.holds} {spoken(periods, periodMinutes)}</span>
    </div>
  )
}
