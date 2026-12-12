import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError, USE_LLM, USE_STUBS, match, num, parseText, registerDeal } from '../api'
import { useStatus } from '../components/Layout'
import { clock, gpus, money, periodName, whenLong } from '../format'
import type { DealCreated, Fleet, MatchRequest, MatchResult, Option, Workload } from '../types'
import { W } from '../words'

const M = W.match

// Starting values from the plan, section 6.6. Tin tunes these; keep them in step with the server.
const PRESETS: Record<string, { input: number; output: number; first: number; ms: number }> = {
  chat: { input: 1000, output: 250, first: 2, ms: 100 },
  qa: { input: 500, output: 150, first: 2, ms: 100 },
  lookup: { input: 4000, output: 300, first: 3, ms: 100 },
  summarize: { input: 8000, output: 500, first: 5, ms: 150 },
  code: { input: 2000, output: 500, first: 2, ms: 50 },
}
// Assumption, to confirm with Tin: relaxed allows 1.5 times the preset's time, fast allows half.
const FEEL: Record<string, number> = { relaxed: 1.5, normal: 1, fast: 0.5 }

const blank = { kind: 'chat', model_id: '', users: 1, feel: 'normal', budget: '', periods: 2 }

function toWorkload(q: typeof blank): Workload {
  const p = PRESETS[q.kind], f = FEEL[q.feel]
  return {
    kind: q.kind, model_id: q.model_id.trim(), bits: 16, users_at_peak: q.users,
    input_tokens: p.input, output_tokens: p.output, context_tokens: Math.max(4000, p.input + p.output),
    ms_per_token: p.ms * f, first_token_s: p.first * f,
    budget_per_month: q.budget === '' ? null : Number(q.budget), start: new Date().toISOString(), periods: q.periods,
  }
}

export function Match() {
  const { token = '' } = useParams()
  const st = useStatus()
  const pm = st?.period_minutes ?? 10
  const [fleet, setFleet] = useState<Fleet>('ours')
  const [text, setText] = useState('')
  const [q, setQ] = useState(blank)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<MatchResult | null>(null)
  const [draft, setDraft] = useState<Workload | null>(null)
  const [answers, setAnswers] = useState<string[]>([])
  const [picked, setPicked] = useState<Option | null>(null)
  const fiveRef = useRef<HTMLFormElement>(null)
  const noMachines = fleet === 'ours' && st !== null && st.machines_connected === 0 && !USE_STUBS

  function choose(f: Fleet) { setFleet(f); setResult(null); setError(null) }

  async function run(req: Omit<MatchRequest, 'fleet'>) {
    setBusy(true); setError(null)
    try {
      const r = await match(token, { fleet, ...req })
      setResult(r); setDraft(r.form); setAnswers(r.questions.map(() => ''))
    } catch (e) {
      setResult(null); setError(e instanceof Error ? e.message : W.errors.generic)
    } finally { setBusy(false) }
  }

  async function fromText(e: FormEvent) {
    e.preventDefault(); setNotice(null)
    if (!text.trim()) return
    const term = { start: new Date().toISOString(), periods: q.periods }
    if (USE_STUBS) return run({ text, ...term })
    if (!USE_LLM) { setNotice(M.llmOff); fiveRef.current?.querySelector('select')?.focus(); return }
    setBusy(true)
    try {
      const parsed = await parseText(text)
      await run({ text, parsed, ...term })
    } catch {
      setBusy(false); setNotice(M.notRead); fiveRef.current?.querySelector('select')?.focus()
    }
  }

  const fromFive = (e: FormEvent) => {
    e.preventDefault()
    const form = toWorkload(q)
    run({ form, start: form.start, periods: form.periods })
  }
  const again = (e: FormEvent) => {
    e.preventDefault()
    if (!draft) return
    // The contract has no field for answers to follow-up questions yet. Sent as `answers` until agreed.
    run({ form: draft, start: draft.start, periods: draft.periods, ...(answers.some(a => a.trim()) ? { answers } : {}) })
  }
  const edit = (k: keyof Workload, v: string) =>
    setDraft(d => d && { ...d, [k]: k === 'budget_per_month' ? (v === '' ? null : Number(v)) : typeof d[k] === 'number' ? Number(v) : v })

  const best = result?.options.find(o => o.available !== false)
  const saving = result?.by_habit && best?.per_month != null ? result.by_habit.per_month - best.per_month : null

  return (
    <>
      <h1>{M.title}</h1>
      <fieldset className="switch">
        <legend>{M.fleet}</legend>
        {([['ours', M.ours, M.oursHint], ['lightning_list', M.list, M.listHint]] as [Fleet, string, string][]).map(([f, label, hint]) => (
          <label key={f} className="check">
            <input type="radio" name="fleet" checked={fleet === f} onChange={() => choose(f)} />
            <span><b>{label}</b> <span className="muted">{hint}</span></span>
          </label>
        ))}
      </fieldset>

      {noMachines ? (
        <div className="card empty">
          <p>{W.empty.machines}</p>
          <button onClick={() => choose('lightning_list')}>{M.useList}</button>
        </div>
      ) : (
        <div className="inputs">
          <form className="card" onSubmit={fromText}>
            <label htmlFor="paste"><b>{M.paste}</b></label>
            <p className="muted">{M.pasteHint}</p>
            <textarea id="paste" rows={7} value={text} onChange={e => setText(e.target.value)} />
            <p className="row"><button className="primary right" disabled={busy || !text.trim()}>{M.go}</button></p>
            {notice && <p className="note" role="status">{notice}</p>}
          </form>

          <form className="card" onSubmit={fromFive} ref={fiveRef}>
            <b>{M.orFive}</b>
            <label>{M.q1}
              <select value={q.kind} onChange={e => setQ({ ...q, kind: e.target.value })}>
                {Object.entries(W.kinds).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select></label>
            <label>{M.q2}
              <input required value={q.model_id} onChange={e => setQ({ ...q, model_id: e.target.value })} aria-describedby="q2h" />
              <span id="q2h" className="muted">{M.q2Hint}</span></label>
            <label>{M.q3}
              <input type="number" min={1} required value={q.users} onChange={e => setQ({ ...q, users: Number(e.target.value) })} /></label>
            <label>{M.q4}
              <select value={q.feel} onChange={e => setQ({ ...q, feel: e.target.value })}>
                {Object.entries(W.feel).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select></label>
            <fieldset>
              <legend>{M.q5}</legend>
              <label>{M.budget}<input type="number" min={0} value={q.budget} onChange={e => setQ({ ...q, budget: e.target.value })} /></label>
              <label>{M.howLong} {periodName(pm)}
                <input type="number" min={1} max={520} required value={q.periods} onChange={e => setQ({ ...q, periods: Number(e.target.value) })} /></label>
            </fieldset>
            <button className="primary" disabled={busy}>{M.go}</button>
          </form>
        </div>
      )}

      {busy && <p className="muted" role="status">{W.loading}</p>}
      {error && <p className="error" role="alert">{error}</p>}

      {result && draft && (
        <>
          <form className="card understood" onSubmit={again}>
            <h2>{M.understood}</h2>
            <p className="muted">{M.understoodHint}</p>
            <div className="grid">
              {(Object.keys(W.fields) as (keyof Workload)[]).map(k => (
                <label key={k}>{W.fields[k]}
                  {k === 'kind' ? (
                    <select value={draft.kind} onChange={e => edit(k, e.target.value)}>
                      {Object.entries(W.kinds).map(([id, v]) => <option key={id} value={id}>{v}</option>)}
                    </select>
                  ) : k === 'bits' ? (
                    <select value={draft.bits} onChange={e => edit(k, e.target.value)}>
                      {[16, 8, 4].map(b => <option key={b} value={b}>{b}-bit</option>)}
                    </select>
                  ) : (
                    <input type={k === 'model_id' ? 'text' : 'number'} value={draft[k] ?? ''} onChange={e => edit(k, e.target.value)} />
                  )}
                </label>
              ))}
              {result.questions.map((question, i) => (
                <label key={question} className="ask">{question}
                  <input value={answers[i] ?? ''} onChange={e => setAnswers(a => a.map((v, j) => (j === i ? e.target.value : v)))} />
                </label>
              ))}
            </div>
            <h3>{M.assumed}</h3>
            <ul>{result.assumptions.map(a => <li key={a}>{a}</li>)}</ul>
            <p className="row">
              <span>{M.memory}: <b>{result.memory.total_gb} GB</b> <Tag t={result.memory.tag} /></span>
              <button className="right" disabled={busy}>{M.again}</button>
            </p>
          </form>

          <h2>{M.options}</h2>
          {fleet === 'lightning_list' && <p className="note">{M.listNote}</p>}
          <div className="options">
            {result.options.map((o, i) => (
              <article key={o.label} className={'card option' + (o.available === false ? ' off' : '') + (i === 0 ? ' best' : '')}>
                <h3>{o.label}</h3>
                <p className="big">{gpus(o.gpus)}</p>
                <p className="muted">
                  {o.gpus.map(g => [g.site && g.site !== g.chip && `${M.at} ${g.site}`, g.fill_pct && `${g.fill_pct}% ${M.full}`].filter(Boolean).join(', ')).join('; ')}
                </p>
                {o.per_month != null && o.per_hour != null ? (
                  <p><b>{money(o.per_month)}</b> {M.perMonth} <Tag t="calculated" /><br />
                    <span className="muted">{money(o.per_hour, true)} {M.perHour}{o.for_term != null && `, ${money(o.for_term, true)} ${M.forTerm}`}</span></p>
                ) : <p className="muted">{M.noPrice}</p>}
                <p>{o.reason}</p>
                {o.ms_per_token && (
                  <p className="muted">{M.speed}: {num(o.ms_per_token)} ms <Tag t={o.ms_per_token.tag} /><br />{M.restsOn} {o.rests_on}.</p>
                )}
                {o.available === false
                  ? <p className="flag">{M.notFree}.{o.free_from && ` ${M.freeFrom} ${whenLong(o.free_from, pm)}.`}</p>
                  : fleet === 'ours' && o.available === true && o.model_id && o.gpus.length === 1 && o.gpus[0].chip_id &&
                    <button className={i === 0 ? 'primary' : ''} onClick={() => setPicked(o)}>{M.register}</button>}
                <details>
                  <summary>{M.math}</summary>
                  <ul>{[...result.working, ...(o.working ?? [])].filter((x, j, all) => all.indexOf(x) === j).map(x => <li key={x}>{x}</li>)}</ul>
                </details>
              </article>
            ))}
          </div>

          {result.by_habit && saving !== null && (
            <p className="card compare">
              A common default would be {gpus(result.by_habit.gpus)} at {money(result.by_habit.per_month)} a month.{' '}
              {saving > 0 ? <b>The recommended option is {money(saving)} a month less.</b>
                : 'The recommended option costs about the same.'}
            </p>
          )}
        </>
      )}

      {picked && draft && <Register token={token} option={picked} periods={draft.periods} pm={pm} onClose={() => setPicked(null)} />}
    </>
  )
}

function Tag({ t }: { t: string }) { return <span className="tag">{t}</span> }

function Register({ token, option, periods: initial, pm, onClose }:
  { token: string; option: Option; periods: number; pm: number; onClose: () => void }) {
  const [customer, setCustomer] = useState('')
  const [periods, setPeriods] = useState(initial)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState<DealCreated | null>(null)
  const [refusal, setRefusal] = useState<string | null>(null)
  // The contract registers one GPU type per deal. An option with two types needs agreeing with Sacha.
  const g = option.gpus[0]
  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setRefusal(null)
    try {
      setDone(await registerDeal(token, {
        end_customer: customer, chip: g.chip_id ?? g.chip, count: g.count, shape: g.shape ?? 1,
        model_id: option.model_id, start: null, periods, seller_name: null,
      }))
    } catch (err) {
      setRefusal(err instanceof ApiError ? err.message : W.errors.generic)
    } finally { setBusy(false) }
  }
  const R = W.registerDialog
  return (
    <dialog className="card" aria-labelledby="reg-title" onClose={onClose} ref={el => { if (el && !el.open) el.showModal() }}>
      <h2 id="reg-title">{R.title}</h2>
      <p className="big">{gpus(option.gpus)} · {option.model_id}</p>
      {done ? (
        <>
          <p role="status"><b>{done.message}</b></p>
          <p className="muted">{R.heldAt} {done.hold.site} {R.until} {clock(done.hold.expires_at)}.</p>
          <p className="row"><Link to={`/p/${token}/deals`}>{R.seeDeals}</Link><button className="right" onClick={onClose}>{R.close}</button></p>
        </>
      ) : (
        <form onSubmit={submit}>
          <label>{R.customer}<input required value={customer} onChange={e => setCustomer(e.target.value)} autoFocus /></label>
          <label>{M.howLong} {periodName(pm)}
            <input type="number" min={1} required value={periods} onChange={e => setPeriods(Number(e.target.value))} /></label>
          {refusal && <p className="error" role="alert">{refusal}</p>}
          <p className="row"><button type="button" onClick={onClose}>{R.cancel}</button>
            <button className="primary right" disabled={busy}>{R.confirm}</button></p>
        </form>
      )}
    </dialog>
  )
}
