// C22: the desk registers a deal for a seller. Pick a registered partner (capped at what it may sell) or,
// for a Lightning seller without a partner link, type a name. Same rules and hold as a partner's own deal.
import { useState } from 'react'
import type { FormEvent } from 'react'
import { deskDeal } from '../../api'
import { clock } from '../../format'
import { defaultLength, toPeriods } from '../../duration'
import type { Unit } from '../../duration'
import type { Machine, Partner } from '../../types'
import { W } from '../../words'
import { Length } from './Length'

const S = W.desk.seller
const OTHER = 'other'

export function SellerDeal({ machines, partners, periodMinutes, done }: {
  machines: Machine[]; partners: Partner[]; periodMinutes: number; done: () => void
}) {
  const usable = machines.filter(m => m.via !== 'browser')
  const first = defaultLength(periodMinutes)
  const [seller, setSeller] = useState('')          // a partner id, OTHER, or '' before choosing
  const [otherName, setOtherName] = useState('')
  const [customer, setCustomer] = useState('')
  const [chip, setChip] = useState('')
  const [count, setCount] = useState(1)
  const [start, setStart] = useState('')
  const [amount, setAmount] = useState(first.amount)
  const [unit, setUnit] = useState<Unit>(first.unit)
  const [model, setModel] = useState('')
  const [busy, setBusy] = useState(false)
  const [said, setSaid] = useState<{ ok: boolean; text: string } | null>(null)

  const partner = partners.find(p => String(p.id) === seller) ?? null
  const isOther = seller === OTHER
  const allowance = (c: string) => {
    const a = partner?.allocations.find(x => x.chip === c)
    return a ? { max: a.max_gpus, left: Math.max(0, a.max_gpus - a.used) } : null
  }
  const choices = partner ? usable.filter(m => allowance(m.chip_id)) : usable
  const picked = usable.find(m => m.chip_id === chip)
  const cap = partner && chip ? allowance(chip)?.left ?? 0 : undefined
  const blocked = cap === 0
  const periods = toPeriods(amount, unit, periodMinutes)

  function pickSeller(v: string) {
    setSeller(v); setSaid(null)
    const p = partners.find(x => String(x.id) === v)
    if (p && chip && !p.allocations.some(a => a.chip === chip)) { setChip(''); setModel('') }
  }
  function pickChip(c: string) {
    setChip(c); setModel('')
    const a = partner?.allocations.find(x => x.chip === c)
    if (a) setCount(n => Math.max(1, Math.min(n, a.max_gpus - a.used)))
  }

  async function send(e: FormEvent) {
    e.preventDefault(); setSaid(null); setBusy(true)
    try {
      const r = await deskDeal({
        // seller_name too, so a server without partner_id (before PR 37) still takes the deal
        seller_name: isOther ? otherName.trim() : partner?.name ?? null, partner_id: partner?.id ?? null,
        end_customer: customer, chip, count, shape: 1,
        start: start ? new Date(start).toISOString() : null, periods, model_id: model || null,
      })
      setSaid({ ok: true, text: `${r.message} ${S.held} ${clock(r.hold.expires_at)}.` })
      setCustomer(''); done()
    } catch (err) {
      setSaid({ ok: false, text: err instanceof Error ? err.message : W.errors.generic })
    } finally { setBusy(false) }
  }

  return (
    <form className="card deal-form" onSubmit={send}>
      <h2>{S.title}</h2>
      <p className="muted">{S.what}</p>
      <div className="form-grid">
        <label>{S.sellerName}
          <select required value={seller} onChange={e => pickSeller(e.target.value)}>
            <option value="" disabled>{S.choose}</option>
            {partners.length > 0 && <optgroup label={S.partnersGroup}>
              {partners.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
            </optgroup>}
            <optgroup label={S.otherGroup}><option value={OTHER}>{S.other}</option></optgroup>
          </select>
          {partners.length === 0 && <span className="muted small">{S.noPartners}</span>}
        </label>
        {isOther && <label>{S.otherName}<input required value={otherName} onChange={e => setOtherName(e.target.value)} />
          <span className="muted small">{S.otherHint}</span></label>}
        <label>{S.customer}<input required value={customer} onChange={e => setCustomer(e.target.value)} /></label>
        <label>{S.machine}
          <select required value={chip} onChange={e => pickChip(e.target.value)} disabled={!seller || (partner !== null && choices.length === 0)}>
            <option value="" disabled>{S.choose}</option>
            {choices.map(m => {
              const a = allowance(m.chip_id)
              const note = [m.up ? '' : W.desk.down, a ? (a.left ? `${a.left} ${S.of} ${a.max} ${S.left}` : S.allUsed) : ''].filter(Boolean).join(', ')
              return <option key={m.id} value={m.chip_id} disabled={a?.left === 0}>{m.name}{note ? ` (${note})` : ''}</option>
            })}
          </select>
          {partner && choices.length === 0 && <span className="error small">{partner.name} {S.nothingToSell}</span>}
        </label>
        <label>{S.count}
          <input type="number" inputMode="numeric" min={1} max={cap || undefined} required disabled={blocked} value={count}
            onChange={e => setCount(cap ? Math.min(+e.target.value, cap) : +e.target.value)} />
          {partner && picked && cap !== undefined && cap > 0 &&
            <span className="muted small">{partner.name} {S.mayStill} {cap} {S.on} {picked.name}</span>}
        </label>
        <label>{S.start}<input type="datetime-local" value={start} onChange={e => setStart(e.target.value)} />
          <span className="muted small">{S.startNow}</span></label>
        <Length amount={amount} unit={unit} periodMinutes={periodMinutes} onChange={(a, u) => { setAmount(a); setUnit(u) }} />
        <label>{S.model}
          <select value={model} onChange={e => setModel(e.target.value)}>
            <option value="">{S.noModel}</option>
            {(picked?.models_available ?? []).map(x => <option key={x} value={x}>{x}</option>)}
          </select></label>
      </div>
      <div className="form-actions">
        <button className="primary" disabled={!chip || blocked || busy || (cap !== undefined && count > cap)}>{S.go}</button>
        {said && <span className={said.ok ? 'muted' : 'error'} role={said.ok ? 'status' : 'alert'}>{said.text}</span>}
      </div>
    </form>
  )
}
