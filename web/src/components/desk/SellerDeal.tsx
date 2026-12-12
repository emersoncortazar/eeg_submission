// C22: the desk registers a deal for one of Monica's own sellers. Same rules and hold as a partner's deal.
import { useState } from 'react'
import type { FormEvent } from 'react'
import { deskDeal } from '../../api'
import { clock } from '../../format'
import type { Machine } from '../../types'
import { W } from '../../words'

const S = W.desk.seller

export function SellerDeal({ machines, done }: { machines: Machine[]; done: () => void }) {
  const usable = machines.filter(m => m.via !== 'browser')
  const [seller, setSeller] = useState('')
  const [customer, setCustomer] = useState('')
  const [chip, setChip] = useState('')
  const [count, setCount] = useState(1)
  const [start, setStart] = useState('')
  const [periods, setPeriods] = useState(3)
  const [model, setModel] = useState('')
  const [said, setSaid] = useState<{ ok: boolean; text: string } | null>(null)
  const picked = usable.find(m => m.chip_id === chip)

  async function send(e: FormEvent) {
    e.preventDefault(); setSaid(null)
    try {
      const r = await deskDeal({
        seller_name: seller, end_customer: customer, chip, count, shape: 1,
        start: start ? new Date(start).toISOString() : null, periods, model_id: model || null,
      })
      setSaid({ ok: true, text: `${r.message} ${S.held} ${clock(r.hold.expires_at)}.` })
      setCustomer(''); done()
    } catch (err) {
      setSaid({ ok: false, text: err instanceof Error ? err.message : W.errors.generic })
    }
  }

  return (
    <form className="card" onSubmit={send}>
      <h2>{S.title}</h2>
      <div className="grid">
        <label>{S.sellerName}<input required value={seller} onChange={e => setSeller(e.target.value)} /></label>
        <label>{S.customer}<input required value={customer} onChange={e => setCustomer(e.target.value)} /></label>
        <label>{S.machine}
          <select required value={chip} onChange={e => { setChip(e.target.value); setModel('') }}>
            <option value="" disabled>{S.choose}</option>
            {usable.map(m => <option key={m.id} value={m.chip_id}>{m.name}{m.up ? '' : ` (${W.desk.down})`}</option>)}
          </select></label>
        <label>{S.count}<input type="number" min={1} required value={count} onChange={e => setCount(+e.target.value)} /></label>
        <label>{S.start}<input type="datetime-local" value={start} onChange={e => setStart(e.target.value)} />
          <span className="muted">{S.startNow}</span></label>
        <label>{S.periods}<input type="number" min={1} max={520} required value={periods} onChange={e => setPeriods(+e.target.value)} /></label>
        <label>{S.model}
          <select value={model} onChange={e => setModel(e.target.value)}>
            <option value="">{S.noModel}</option>
            {(picked?.models_available ?? []).map(x => <option key={x} value={x}>{x}</option>)}
          </select></label>
      </div>
      <div className="row">
        <button className="primary" disabled={!chip}>{S.go}</button>
        {said && <span className={said.ok ? 'muted' : 'error'} role={said.ok ? 'status' : 'alert'}>{said.text}</span>}
      </div>
    </form>
  )
}
