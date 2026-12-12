// C44: the operator types their own price per hour for a machine. Empty means not set; nothing is filled in.
import { useState } from 'react'
import { setPrice } from '../../api'
import { W } from '../../words'

export function PriceBox({ id, price, onError }: { id: number; price: number | null; onError: (m: string) => void }) {
  const [value, setValue] = useState(price === null ? '' : String(price))
  const [saved, setSaved] = useState(false)
  async function save() {
    const v = value.trim() === '' ? null : Number(value)
    if (v === price) return
    try { await setPrice(id, v); setSaved(true); setTimeout(() => setSaved(false), 1500) }
    catch (err) { onError(err instanceof Error ? err.message : W.errors.generic) }
  }
  return (
    <span className="row">
      $<input type="number" min={0} step="0.01" style={{ width: '6em' }} aria-label={W.desk.price}
        placeholder={W.desk.pricePlaceholder} value={value}
        onChange={e => setValue(e.target.value)} onBlur={save} onKeyDown={e => e.key === 'Enter' && save()} />
      {saved && <span className="muted">{W.desk.priceSaved}</span>}
    </span>
  )
}
