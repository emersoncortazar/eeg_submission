// An operator sets a rate on one machine. Editing or calculating a suggestion never publishes it.
import { useEffect, useRef, useState } from 'react'
import { setPrice } from '../../api'
import { hourlyRate, suggestedRate } from '../../hourlyRate'
import type { Machine } from '../../types'
import { W } from '../../words'

const D = W.desk, R = D.rates
const dollars = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 4 })
type Props = { machine: Machine; onSaved: (price: number | null) => void }

export function PriceBox({ machine, onSaved }: Props) {
  const price = machine.operator_price_per_hour
  const [editing, setEditing] = useState(false)
  const [saved, setSaved] = useState<number | null>()
  const label = price === null ? D.pricePlaceholder : dollars.format(price)
  return (
    <>
      <button type="button" aria-label={`${R.edit} ${machine.name}, ${label}`} aria-haspopup="dialog"
        onClick={() => { setSaved(undefined); setEditing(true) }}>{label}</button>
      {saved === price && <small className="muted" role="status"> {D.priceSaved}</small>}
      {editing && <RateEditor machine={machine} close={() => setEditing(false)}
        onSaved={v => { setSaved(v); onSaved(v) }} />}
    </>
  )
}

function RateEditor({ machine, close, onSaved }: Props & { close: () => void }) {
  const [initial] = useState(machine.operator_price_per_hour)
  const [draft, setDraft] = useState(String(initial ?? ''))
  const [cost, setCost] = useState('')
  const [margin, setMargin] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const pending = useRef(false)
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    if (dialog.current && !dialog.current.open) dialog.current.showModal()
  }, [])
  const rate = hourlyRate(draft), suggestion = suggestedRate(cost, margin)
  const stale = initial !== machine.operator_price_per_hour
  async function save(value: number | null) {
    if (pending.current || stale || value === initial) return
    pending.current = true
    setSaving(true); setError('')
    try {
      await setPrice(machine.id, value)
      onSaved(value)
      dialog.current?.close()
    } catch (err) {
      pending.current = false
      setError(err instanceof Error ? err.message : W.errors.generic)
      setSaving(false)
    }
  }

  return (
    <dialog className="card" ref={dialog} aria-labelledby="rate-title" onClose={close} onCancel={e => saving && e.preventDefault()}>
      <h2 id="rate-title">{R.edit} {machine.name}</h2>
      <label>{D.price}
        <input inputMode="decimal" autoFocus disabled={saving} value={draft} aria-invalid={rate === null && !!draft}
          onChange={e => { setDraft(e.target.value); setError('') }} />
      </label>
      {draft && rate === null && <p className="error" role="alert">{R.invalid}</p>}
      {machine.via !== 'import' && (
        <>
          <p className="muted">{R.unset}</p>
          <details className="note">
            <summary>{R.suggest}</summary>
            <label>{R.cost}<input inputMode="decimal" value={cost} disabled={saving} onChange={e => setCost(e.target.value)} /></label>
            <label>{R.margin}<input inputMode="decimal" value={margin} disabled={saving} onChange={e => setMargin(e.target.value)} /></label>
            {suggestion === null ? <p className={cost && margin ? 'error' : 'muted'}>{R.inputs}</p> : (
              <div className="row">
                <span aria-live="polite">{R.result} <b>{dollars.format(suggestion)} {W.match.perHour}</b> <span className="tag">{W.sell.cost.calculated}</span></span>
                <button type="button" disabled={saving || suggestion === rate}
                  onClick={() => { setDraft(suggestion.toFixed(2)); setError('') }}>{R.use}</button>
              </div>
            )}
            <details><summary>{W.match.math}</summary><p className="muted">{R.math}</p></details>
          </details>
        </>
      )}
      {(error || stale) && <p className="error" role="alert">{stale ? R.changed : error}</p>}
      <p className="row">
        <button type="button" className="primary" disabled={saving || stale || rate === null || rate === initial}
          onClick={() => void save(rate)}>{saving ? R.saving : R.save}</button>
        {initial !== null && <button type="button" disabled={saving || stale} onClick={() => void save(null)}>{R.clear}</button>}
        <button type="button" disabled={saving} onClick={() => dialog.current?.close()}>{D.cancel}</button>
      </p>
    </dialog>
  )
}
