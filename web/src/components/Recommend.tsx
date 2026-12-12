// At the top of the Lightning tab: what the customer needs goes in, and the GPU to sell them comes out, with the reason.
// The answer is all the server's (POST /match, fleet "lightning_list"). This screen adds only what another cloud lists
// for the same GPU. It is shown once the server says it can answer (recommend_ready on GET /status).
import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, match, models as listModels, num, prices as listPrices, readText } from '../api'
import { SLOTS, missing, read, unsure } from '../ask'
import type { Need, Slot } from '../ask'
import { gpus, money } from '../format'
import type { MatchResult, Option, Prices } from '../types'
import { useLoad } from '../useLoad'
import { W } from '../words'
import { useStatus } from './Layout'
import { toWorkload } from '../workload'

const R = W.sell, M = W.match, T = W.sell.talk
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

type Line = { from: 'us' | 'them'; text: string }
const FIRST: Line[] = [{ from: 'us', text: `${T.hello} ${T.ask.kind}` }]
const PEOPLE = [10, 50, 200, 1000]

export function Recommend() {
  const [need, setNeed] = useState<Need>({})
  const [lines, setLines] = useState<Line[]>(FIRST)
  const [draft, setDraft] = useState('')
  const [among, setAmong] = useState<string[]>([])     // after just "llama": the models it could be
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<MatchResult | null>(null)
  const known = useLoad(listModels, [])
  // The two smallest run on our laptops; nobody sizes a data center GPU for them.
  const choices = known.data?.models.filter(m => m.params_billion >= 2) ?? []
  const others = useLoad<Prices | null>(() => listPrices().catch(() => null), [])
  const asking = missing(need)
  const st = useStatus()
  const log = useRef<HTMLDivElement>(null)
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight }) }, [lines, busy])

  /** One filled field in plain words, for the list of what is known and for "Understood: ...". */
  const show = (s: Slot, n: Need, inSentence = false): string => {
    if (s === 'kind') return inSentence ? W.kinds[n.kind!].toLowerCase() : W.kinds[n.kind!]
    if (s === 'model_id') return choices.find(m => m.id === n.model_id)?.name ?? n.model_id!
    if (s === 'users') return inSentence ? `${n.users!.toLocaleString()} ${T.people}` : n.users!.toLocaleString()
    return inSentence ? `${W.feel[n.feel!].toLowerCase()} ${T.answers}` : W.feel[n.feel!]
  }

  async function work(n: Need) {
    setBusy(true)
    const ask = (bits: number) => {
      const form = toWorkload({ kind: n.kind!, model_id: n.model_id!, users: n.users!, feel: n.feel!, budget: '', periods: 4 }, bits)
      return match('', { fleet: 'lightning_list', form, start: form.start, periods: form.periods })
    }
    try {
      // A model too big for one GPU at full size may still fit stored in half the space. The answer then says so.
      setResult(await ask(16).catch(err => { if (err instanceof ApiError && err.code === 'no_match') return ask(8); throw err }))
      setLines(l => [...l, { from: 'us', text: T.done }])
    }
    catch (err) { setResult(null); setLines(l => [...l, { from: 'us', text: `${T.failed} ${err instanceof Error ? err.message : W.errors.generic}` }]) }
    finally { setBusy(false) }
  }

  /** A typed message, or a pressed choice (which says exactly which field it fills). */
  async function say(text: string, pressed?: Need) {
    if (busy || !text.trim()) return
    setDraft('')
    setLines(l => [...l, { from: 'them', text: text.trim() }])
    // Claude reads a typed message when the server has a key. Any failure falls back to the fixed rules in ask.ts.
    let got = pressed, note: string | null = null
    if (!got && st?.reads_with_model) {
      setBusy(true)
      const r = await readText(text.trim(), need, asking).catch(() => null)
      setBusy(false)
      if (r) { got = r.fields; note = r.say }
    }
    got ??= read(text, choices, asking)
    // Just "llama" names two models: ask which, with only those as choices.
    const maybe = pressed || got.model_id ? [] : unsure(text, choices)
    const few = got.model_id ? [] : maybe.length ? maybe.map(m => m.id) : among
    setAmong(few)
    const names = choices.filter(m => few.includes(m.id)).map(m => m.name)
    const q = (s: Slot) => s === 'model_id' && names.length ? `${T.which} ${names.join(` ${T.or} `)}?` : T.ask[s]
    const fresh = SLOTS.filter(s => got[s] !== undefined && got[s] !== need[s])
    if (fresh.length === 0) {
      const reply = maybe.length ? `${note ? `${note} ` : ''}${q('model_id')}` : asking ? `${note ?? T.missed} ${q(asking)}` : note ?? T.missedChange
      setLines(l => [...l, { from: 'us', text: reply }])
      return
    }
    const next = { ...need, ...got }, still = missing(next)
    const understood = `${T.got} ${fresh.map(s => show(s, next, true)).join(', ')}.`
    setNeed(next)
    setLines(l => [...l, { from: 'us', text: `${note ? `${note} ` : ''}${understood} ${still ? q(still) : T.working}` }])
    if (!still) void work(next)
  }
  const send = (e: FormEvent) => { e.preventDefault(); void say(draft) }
  const again = () => { setNeed({}); setAmong([]); setLines(FIRST); setResult(null); setDraft('') }

  const best = result?.options.find(o => o.available !== false), rest = result?.options.filter(o => o !== best && gpus(o.gpus) !== (best && gpus(best.gpus))) ?? []
  const saving = result?.by_habit && best?.per_month != null ? result.by_habit.per_month - best.per_month : 0

  return (
    <section className="sell">
      <div className="card talk">
        <h2 className="big">{R.title}</h2>
        <dl className="filled">
          {SLOTS.map(s => <div key={s} className={need[s] === undefined ? undefined : 'has'}><dt>{T.slot[s]}</dt><dd>{need[s] === undefined ? T.needed : show(s, need)}</dd></div>)}
        </dl>
        <div className="log" ref={log} role="log" aria-live="polite">
          {lines.map((l, i) => <p key={i} className={l.from}><span className="who">{l.from === 'us' ? T.us : T.you}</span>{l.text}</p>)}
          {busy && <p className="us"><span className="who">{T.us}</span>{W.loading}</p>}
        </div>
        {!busy && asking && (
          <div className="picks" role="group" aria-label={T.ask[asking]}>
            {asking === 'kind' && Object.entries(W.kinds).map(([k, v]) => <button type="button" key={k} onClick={() => void say(v, { kind: k })}>{v}</button>)}
            {asking === 'model_id' && choices.filter(m => among.length === 0 || among.includes(m.id)).map(m => <button type="button" key={m.id} onClick={() => void say(m.name, { model_id: m.id })}>{m.name}</button>)}
            {asking === 'users' && PEOPLE.map(n => <button type="button" key={n} onClick={() => void say(n.toLocaleString(), { users: n })}>{n.toLocaleString()}</button>)}
            {asking === 'feel' && Object.entries(W.feel).map(([k, v]) => <button type="button" key={k} onClick={() => void say(v, { feel: k })}>{v}</button>)}
          </div>
        )}
        <form className="say" onSubmit={send}>
          <input aria-label={T.boxLabel} placeholder={T.box} value={draft} onChange={e => setDraft(e.target.value)} autoComplete="off" />
          <button className="primary" disabled={busy || !draft.trim()}>{T.send}</button>
          {lines.length > 1 && <button type="button" onClick={again} disabled={busy}>{T.again}</button>}
        </form>
        {known.error && <p className="error" role="alert">{known.error}</p>}
        <p className="muted">{st?.reads_with_model ? T.howModel : T.how}</p>
      </div>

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
