import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useParams } from 'react-router-dom'
import { myDeals, num, tryDeal } from '../api'
import { useStatus } from '../components/Layout'
import { length, timeLeft, whenLong } from '../format'
import { useLoad } from '../useLoad'
import { W } from '../words'
import { useCellLabels } from '../hig'
import type { Deal } from '../types'

const T = W.deals.tryIt

/** One question to the model an approved deal is running. The reply and its speed come from that machine. */
function TryIt({ token, deal }: { token: string; deal: Deal }) {
  const [prompt, setPrompt] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [answer, setAnswer] = useState<{ reply: string; speed: number } | null>(null)
  const ready = deal.job?.status === 'running'
  async function ask(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError(null)
    try {
      const r = await tryDeal(token, deal.id, prompt.trim())
      setAnswer({ reply: r.reply, speed: num(r.tokens_per_s) })
    } catch (err) { setError(err instanceof Error ? err.message : W.errors.generic) }
    setBusy(false)
  }
  return (
    <form className="card" onSubmit={ask}>
      <h2>{T.title}</h2>
      <p className="muted">{deal.model_id} {T.on} · {deal.count} x {deal.chip_name}</p>
      {!ready && <p className="muted" role="status">{T.loading}</p>}
      <label>{T.question}<input required value={prompt} onChange={e => setPrompt(e.target.value)} placeholder={T.example} maxLength={400} /></label>
      <button className="primary" disabled={busy || !ready}>{busy ? T.asking : T.ask}</button>
      {error && <p className="error" role="alert">{error}</p>}
      {answer && (
        <div aria-live="polite">
          <p>{answer.reply}</p>
          <p className="muted">{T.from} {deal.chip_name}{Number.isFinite(answer.speed) && <> · {answer.speed.toFixed(1)} {T.speed} <span className="tag">{T.measured}</span></>}</p>
        </div>
      )}
    </form>
  )
}

export function MyDeals() {
  const { token = '' } = useParams()
  const pm = useStatus()?.period_minutes ?? 10
  const { data, error } = useLoad(() => myDeals(token), [token], 5000)
  const [now, setNow] = useState(Date.now())
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t) }, [])
  useCellLabels()
  return (
    <div className="hig">
      <h1>{W.deals.title}</h1>
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <p className="muted">{W.loading}</p>}
      {data && data.deals.length === 0 && <p className="card empty">{W.empty.deals}</p>}
      {data && data.deals.length > 0 && (
        <div className="scroll"><table>
          <thead><tr><th>Customer</th><th>On</th><th>Starts</th><th>Length</th><th>Status</th><th>Hold</th></tr></thead>
          <tbody>{data.deals.map(d => {
            const left = d.hold_expires_at ? timeLeft(d.hold_expires_at, now) : null
            return (
              <tr key={d.id}>
                <td>{d.end_customer}{d.conflict && <><br /><span className="flag">{W.deals.conflict}</span></>}</td>
                <td>{d.count} x {d.chip_name}</td>
                <td>{whenLong(d.start, pm)}</td>
                <td>{length(d.periods, pm)}</td>
                <td><span className={'status ' + d.status}>{W.deals.status[d.status] ?? d.status}</span></td>
                <td>{left && `${left} ${W.deals.holdLeft}`}</td>
              </tr>
            )
          })}</tbody>
        </table></div>
      )}
      {data?.deals.filter(d => (d.status === 'approved' || d.status === 'signed') && d.model_id).map(d => <TryIt key={d.id} token={token} deal={d} />)}
    </div>
  )
}
