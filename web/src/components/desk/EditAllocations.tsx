// What one partner may sell: a number of GPUs per machine. Saves with PUT /partners/{id}/allocations.
import { useState } from 'react'
import { setAllocations } from '../../api'
import type { Machine, Partner } from '../../types'
import { W } from '../../words'

const D = W.desk

export function EditAllocations({ partner, machines, done, cancel }:
  { partner: Partner; machines: Machine[]; done: () => void; cancel: () => void }) {
  const start = Object.fromEntries(partner.allocations.map(a => [a.chip, a.max_gpus]))
  const [max, setMax] = useState<Record<string, number>>(start)
  const [error, setError] = useState<string | null>(null)
  const chips = [...new Set([...machines.filter(m => m.via !== 'browser').map(m => m.chip_id), ...Object.keys(start)])]
  const nameOf = (chip: string) => machines.find(m => m.chip_id === chip)?.name ?? chip

  async function save() {
    setError(null)
    try {
      await setAllocations(partner.id, Object.entries(max).filter(([, n]) => n > 0).map(([chip, n]) => ({ chip, max_gpus: n })))
      done()
    } catch (err) { setError(err instanceof Error ? err.message : W.errors.generic) }
  }

  return (
    <div>
      {chips.map(chip => (
        <label key={chip} className="check">
          <input type="number" min={0} style={{ width: '5em' }} value={max[chip] ?? 0}
            onChange={e => setMax(m => ({ ...m, [chip]: Math.max(0, Math.floor(+e.target.value || 0)) }))} />
          {D.gpusLabel} on {nameOf(chip)}
        </label>
      ))}
      <span className="row">
        <button className="primary" onClick={save}>{D.save}</button>
        <button onClick={cancel}>{D.cancel}</button>
        {error && <span className="error" role="alert">{error}</span>}
      </span>
    </div>
  )
}
