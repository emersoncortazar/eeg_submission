// At the top of the Lightning tab: what the customer needs goes in, and the GPU to sell them comes out, with the reason.
// The answer is all the server's (POST /match, fleet "lightning_list"). This screen adds only what another cloud lists
// for the same GPU. It is shown once the server says it can answer (recommend_ready on GET /status).
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, match, models as listModels, num, prices as listPrices } from '../api'
import { gpus, money } from '../format'
import type { MatchResult, Option, Prices } from '../types'
import { useLoad } from '../useLoad'
import { W } from '../words'
import { toWorkload } from '../workload'

const R = W.sell, M = W.match
const plain = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, '')

/** What other clouds list for the same GPUs, for a month of 720 hours. Null unless every GPU in the option has a price there. */
function elsewhere(o: Option, data: Prices | null): { provider: string; month: number; url: string }[] {
  const found = [...new Set(data?.prices.map(p => p.provider))].filter(p => p !== 'Lightning')
  return found.flatMap(provider => {
    const rows = o.gpus.map(g => ({ g, p: data!.prices.find(p => p.provider === provider && [g.chip, g.chip_id ?? ''].some(c => plain(c) === plain(p.gpu))) }))
    return rows.every(r => r.p) ? [{ provider, month: 720 * rows.reduce((t, r) => t + r.g.count * r.p!.price_per_hour, 0), url: rows[0].p!.source_url }] : []
  })
}

function Fit({ o }: { o: Option }) {
  return <>{o.gpus.map(g => g.fill_pct !== undefined && (
    <label className="meter" key={g.chip}><span>{R.memoryUsed}{o.gpus.length > 1 && `, ${g.chip}`}<b>{g.fill_pct}%</b></span><progress value={g.fill_pct} max={100} /></label>
  ))}</>
}

function Math_({ lines }: { lines: string[] }) {
  return lines.length === 0 ? null : <details><summary>{M.math}</summary><ul>{[...new Set(lines)].map(x => <li key={x}>{x}</li>)}</ul></details>
}

export function Recommend() {
  const [kind, setKind] = useState('chat')
  const [model, setModel] = useState('')
  const [users, setUsers] = useState(50)
  const [feel, setFeel] = useState('normal')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<MatchResult | null>(null)
  const known = useLoad(listModels, [])
  // The two smallest run on our laptops; nobody sizes a data center GPU for them.
  const choices = known.data?.models.filter(m => m.params_billion >= 2) ?? []
  const chosen = model || choices[0]?.id || ''
  const others = useLoad<Prices | null>(() => listPrices().catch(() => null), [])

  async function ask(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError(null)
    const ask = (bits: number) => {
      const form = toWorkload({ kind, model_id: chosen, users, feel, budget: '', periods: 4 }, bits)
      return match('', { fleet: 'lightning_list', form, start: form.start, periods: form.periods })
    }
    try {
      // A model too big for one GPU at full size may still fit stored in half the space. The answer then says so.
      setResult(await ask(16).catch(err => { if (err instanceof ApiError && err.code === 'no_match') return ask(8); throw err }))
    }
    catch (err) { setResult(null); setError(err instanceof Error ? err.message : W.errors.generic) }
    finally { setBusy(false) }
  }
  const best = result?.options.find(o => o.available !== false), rest = result?.options.filter(o => o !== best && gpus(o.gpus) !== (best && gpus(best.gpus))) ?? []
  const saving = result?.by_habit && best?.per_month != null ? result.by_habit.per_month - best.per_month : 0

  return (
    <section className="sell">
      <form className="card" onSubmit={ask}>
        <h2 className="big">{R.title}</h2>
        <div className="tabs" role="group" aria-label={M.q1}>
          {Object.entries(W.kinds).map(([k, v]) => <button type="button" key={k} aria-selected={kind === k} aria-pressed={kind === k} onClick={() => setKind(k)}>{v}</button>)}
        </div>
        <div className="asks">
          <label>{M.q2}
            <select value={chosen} onChange={e => setModel(e.target.value)}>{choices.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}</select></label>
          <label>{R.users}
            <input type="number" required min={1} max={1000000} value={users} onChange={e => setUsers(Number(e.target.value))} /></label>
          <label>{M.q4}
            <select value={feel} onChange={e => setFeel(e.target.value)}>{Object.entries(W.feel).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <button className="primary big-button" disabled={busy}>{busy ? W.loading : R.go}</button>
        </div>
        {error && <p className="error" role="alert">{error}</p>}
      </form>

      {result && !best && <p className="card">{rest[0]?.reason ?? R.none}</p>}
      {result && best && (
        <div aria-live="polite">
          <article className="card answer">
            <div>
              <p className="muted">{R.sellThem}</p>
              <p className="pick">{gpus(best.gpus)}</p>
              <p>{best.reason}</p>
              <Fit o={best} />
              {result.form.bits < 16 && <p className="note">{R.halved}</p>}
            </div>
            <div>
              {best.per_month !== null ? (
                <><p className="cost"><b>{money(best.per_month)}</b> {M.perMonth} <span className="tag">calculated</span></p>
                  {best.per_hour !== null && <p className="muted">{money(best.per_hour, true)} {M.perHour}, {R.onLightning}</p>}</>
              ) : <p className="cost">{W.prices.onRequest}</p>}
              {elsewhere(best, others.data).map(x => <p key={x.provider} className="muted"><a href={x.url} target="_blank" rel="noreferrer">{x.provider}</a>: {money(x.month)} {M.perMonth}</p>)}
              {saving > 0 && <p className="note"><b>{money(saving)} {R.less}</b> {gpus(result.by_habit!.gpus)}, {R.habit}</p>}
              {best.ms_per_token && <p className="muted">{M.speed}: {num(best.ms_per_token)} ms <span className="tag">{best.ms_per_token.tag}</span><br />{M.restsOn} {best.rests_on}.</p>}
            </div>
            <Math_ lines={[...result.assumptions, ...result.working, ...(best.working ?? [])]} />
          </article>
          {rest.length > 0 && (
            <><h3>{R.other}</h3>
              <div className="options">{rest.map(o => (
                <article key={o.label} className={`card option${o.available === false ? ' off' : ''}`}>
                  <p className="muted">{o.label}</p><p className="big">{gpus(o.gpus)}</p>
                  {o.per_month !== null && <p><b>{money(o.per_month)}</b> {M.perMonth}</p>}
                  <p>{o.reason}</p><Math_ lines={o.working ?? []} />
                </article>
              ))}</div></>
          )}
          <p className="muted">{R.estimate} <Link to="/">{R.seeItRun}</Link></p>
        </div>
      )}
    </section>
  )
}
