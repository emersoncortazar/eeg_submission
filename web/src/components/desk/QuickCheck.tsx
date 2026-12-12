// C30: can this be offered? Asks POST /check, which holds nothing.
import { useState } from 'react'
import type { FormEvent } from 'react'
import { check } from '../../api'
import { clock } from '../../format'
import type { CheckResult, Machine } from '../../types'
import { W } from '../../words'

const C = W.desk.check

export function QuickCheck({ machines }: { machines: Machine[] }) {
  const usable = machines.filter(m => m.via !== 'browser')
  const [chip, setChip] = useState('')
  const [count, setCount] = useState(1)
  const [start, setStart] = useState('')
  const [periods, setPeriods] = useState(3)
  const [got, setGot] = useState<CheckResult | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function ask(e: FormEvent) {
    e.preventDefault(); setGot(null); setError(null)
    try {
      setGot(await check({ chip, count, start: start ? new Date(start).toISOString() : null, periods }))
    } catch (err) { setError(err instanceof Error ? err.message : W.errors.generic) }
  }

  return (
    <form className="card" onSubmit={ask}>
      <h2>{C.title}</h2>
      <p className="muted">{C.what}</p>
      <div className="grid">
        <label>{W.desk.seller.machine}
          <select required value={chip} onChange={e => setChip(e.target.value)}>
            <option value="" disabled>{W.desk.seller.choose}</option>
            {usable.map(m => <option key={m.id} value={m.chip_id}>{m.name}</option>)}
          </select></label>
        <label>{W.desk.seller.count}<input type="number" min={1} value={count} onChange={e => setCount(+e.target.value)} /></label>
        <label>{W.desk.seller.start}<input type="datetime-local" value={start} onChange={e => setStart(e.target.value)} /></label>
        <label>{W.desk.seller.periods}<input type="number" min={1} max={520} value={periods} onChange={e => setPeriods(+e.target.value)} /></label>
      </div>
      <div className="row">
        <button className="primary" disabled={!chip}>{C.go}</button>
        {error && <span className="error" role="alert">{error}</span>}
        {got && (got.ok
          ? <span role="status">{C.yes} {got.site}.</span>
          : <span role="status">{C.no}{got.earliest && ` ${C.from} ${clock(got.earliest)}.`}{' '}
              {got.alternative ? `${C.instead} ${got.alternative.name} (${got.alternative.count}).` : C.none}</span>)}
      </div>
    </form>
  )
}
