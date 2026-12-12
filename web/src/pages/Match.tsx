import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError, USE_FAKE, USE_LLM, match, num, parseText, registerDeal } from '../api'
import { gpus, longDate, money } from '../format'
import type { DealCreated, MatchRequest, MatchResult, Option, Workload } from '../types'
import { W } from '../words'

const M = W.match

const EXAMPLES = [
  'Hi, our client is a 5,000 person insurance company. They want an internal chatbot for HR and IT questions, running on an open 8B model. We expect around 20 people using it at the same time at the busiest point, and conversations get long, maybe 4,000 tokens. It needs to feel responsive. They want to start in January and commit for six months. What should we quote them?',
  'A law firm wants to ask questions across its contract library. About 40 lawyers at once at the busiest time, long documents, a 70B open model. Start in February for a year.',
  'Our product summarizes support tickets overnight for a retailer. Speed is not important. 8B model, maybe 5 jobs running together. Three month pilot from January 18.',
]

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
// Placeholder list until data/models.json exists.
const MODELS = [3, 8, 14, 32, 70].map(b => ({ id: `open-${b}b`, name: `${b} billion parameter open model` }))

const blank = { kind: 'chat', model_id: 'open-8b', users: 20, feel: 'normal', budget: '', start: '2027-01-11', weeks: 26 }

function toWorkload(q: typeof blank): Workload {
  const p = PRESETS[q.kind], f = FEEL[q.feel]
  return {
    kind: q.kind, model_id: q.model_id, bits: 16, users_at_peak: q.users,
    input_tokens: p.input, output_tokens: p.output, context_tokens: Math.max(4000, p.input + p.output),
    ms_per_token: p.ms * f, first_token_s: p.first * f,
    budget_per_month: q.budget === '' ? null : Number(q.budget), start: q.start, weeks: q.weeks,
  }
}

export function Match() {
  const { token = '' } = useParams()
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

  async function run(req: MatchRequest) {
    setBusy(true); setError(null)
    try {
      const r = await match(token, req)
      setResult(r); setDraft(r.form); setAnswers(r.questions.map(() => ''))
    } catch (e) {
      setError(e instanceof Error ? e.message : W.errors.generic)
    } finally { setBusy(false) }
  }

  async function fromText(e: FormEvent) {
    e.preventDefault(); setNotice(null)
    if (!text.trim()) return
    if (USE_FAKE) return run({ text, start: q.start, weeks: q.weeks })
    if (!USE_LLM) { setNotice(M.llmOff); fiveRef.current?.querySelector('select')?.focus(); return }
    setBusy(true)
    try {
      const parsed = await parseText(text)
      await run({ text, parsed, start: q.start, weeks: q.weeks })
    } catch {
      setBusy(false); setNotice(M.notRead); fiveRef.current?.querySelector('select')?.focus()
    }
  }

  const fromFive = (e: FormEvent) => { e.preventDefault(); run({ form: toWorkload(q), start: q.start, weeks: q.weeks }) }
  const again = (e: FormEvent) => {
    e.preventDefault()
    if (!draft) return
    // The contract has no field for answers to follow-up questions yet. Sent as `answers` until agreed.
    const extra = answers.some(a => a.trim()) ? { answers } : {}
    run({ form: draft, start: draft.start, weeks: draft.weeks, ...extra } as MatchRequest)
  }
  const edit = (k: keyof Workload, v: string) =>
    setDraft(d => d && { ...d, [k]: typeof d[k] === 'number' ? Number(v) : k === 'budget_per_month' ? (v === '' ? null : Number(v)) : v })

  const best = result?.options.find(o => o.available)
  const saving = result?.by_habit && best ? result.by_habit.per_month - best.per_month : 0

  return (
    <>
      <h1>{M.title}</h1>
      <div className="inputs">
        <form className="card" onSubmit={fromText}>
          <label htmlFor="paste"><b>{M.paste}</b></label>
          <p className="muted">{M.pasteHint}</p>
          <textarea id="paste" rows={7} value={text} onChange={e => setText(e.target.value)} />
          <p className="row">
            <span className="muted">{M.examples}:</span>
            {EXAMPLES.map((x, i) => <button type="button" key={i} onClick={() => setText(x)}>{i + 1}</button>)}
            <button className="primary right" disabled={busy || !text.trim()}>{M.go}</button>
          </p>
          {notice && <p className="note" role="status">{notice}</p>}
        </form>

        <form className="card" onSubmit={fromFive} ref={fiveRef}>
          <b>{M.orFive}</b>
          <label>{M.q1}
            <select value={q.kind} onChange={e => setQ({ ...q, kind: e.target.value })}>
              {Object.entries(W.kinds).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select></label>
          <label>{M.q2}
            <select value={q.model_id} onChange={e => setQ({ ...q, model_id: e.target.value })}>
              {MODELS.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select></label>
          <label>{M.q3}
            <input type="number" min={1} required value={q.users} onChange={e => setQ({ ...q, users: Number(e.target.value) })} /></label>
          <label>{M.q4}
            <select value={q.feel} onChange={e => setQ({ ...q, feel: e.target.value })}>
              {Object.entries(W.feel).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select></label>
          <fieldset>
            <legend>{M.q5}</legend>
            <label>{M.budget}<input type="number" min={0} value={q.budget} onChange={e => setQ({ ...q, budget: e.target.value })} /></label>
            <label>{M.start}<input type="date" required value={q.start} onChange={e => setQ({ ...q, start: e.target.value })} /></label>
            <label>{M.weeks}<input type="number" min={1} max={260} required value={q.weeks} onChange={e => setQ({ ...q, weeks: Number(e.target.value) })} /></label>
          </fieldset>
          <button className="primary" disabled={busy}>{M.go}</button>
        </form>
      </div>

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
                    <input type={k === 'start' ? 'date' : k === 'model_id' ? 'text' : 'number'}
                      value={draft[k] ?? ''} onChange={e => edit(k, e.target.value)} />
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
          <div className="options">
            {result.options.map((o, i) => (
              <article key={o.label} className={'card option' + (o.available ? '' : ' off') + (i === 0 ? ' best' : '')}>
                <h3>{o.label}</h3>
                <p className="big">{gpus(o.gpus)}</p>
                <p className="muted">
                  {o.gpus.map(g => [g.site && `${M.at} ${g.site}`, g.fill_pct && `${g.fill_pct}% ${M.full}`].filter(Boolean).join(', ')).join('; ')}
                </p>
                <p><b>{money(o.per_month)}</b> {M.perMonth}<br />
                  <span className="muted">{money(o.per_hour, true)} {M.perHour}, {money(o.for_term)} {M.forTerm}</span></p>
                <p>{o.reason}</p>
                <p className="muted">{M.speed}: {num(o.ms_per_token)} ms <Tag t={o.ms_per_token.tag} /><br />{M.restsOn} {o.rests_on}.</p>
                {o.available
                  ? <button className={i === 0 ? 'primary' : ''} onClick={() => setPicked(o)}>{M.register}</button>
                  : <p className="flag">{M.notFree}.{o.free_from && ` ${M.freeFrom} ${longDate(o.free_from)}.`}</p>}
                <details>
                  <summary>{M.math}</summary>
                  <ul>{[...result.working, ...(o.working ?? [])].filter((x, j, all) => all.indexOf(x) === j).map(x => <li key={x}>{x}</li>)}</ul>
                </details>
              </article>
            ))}
          </div>

          {result.by_habit && best && (
            <p className="card compare">
              A common default would be {gpus(result.by_habit.gpus)} at {money(result.by_habit.per_month)} a month.{' '}
              {saving > 0 ? <b>The recommended option is {money(saving)} a month less.</b>
                : 'The recommended option costs about the same.'}
            </p>
          )}
        </>
      )}

      {picked && draft && <Register token={token} option={picked} form={draft} onClose={() => setPicked(null)} />}
    </>
  )
}

function Tag({ t }: { t: string }) { return <span className="tag">{t}</span> }

function Register({ token, option, form, onClose }: { token: string; option: Option; form: Workload; onClose: () => void }) {
  const [customer, setCustomer] = useState('')
  const [start, setStart] = useState(form.start)
  const [weeks, setWeeks] = useState(form.weeks)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState<DealCreated | null>(null)
  const [refusal, setRefusal] = useState<string | null>(null)
  // The contract registers one GPU type per deal. An option with two types needs agreeing with Sacha.
  const g = option.gpus[0]
  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setRefusal(null)
    try {
      setDone(await registerDeal(token, {
        end_customer: customer, chip: g.chip, count: g.count,
        shape: (g as { shape?: number }).shape ?? 1, start, weeks, seller_name: null,
      }))
    } catch (err) {
      setRefusal(err instanceof ApiError ? err.message : W.errors.generic)
    } finally { setBusy(false) }
  }
  const R = W.registerDialog
  return (
    <dialog className="card" aria-labelledby="reg-title" onClose={onClose} ref={el => { if (el && !el.open) el.showModal() }}>
      <h2 id="reg-title">{R.title}</h2>
      <p className="big">{gpus(option.gpus)} <span className="muted">{money(option.per_month)} {M.perMonth}</span></p>
      {done ? (
        <>
          <p role="status"><b>{done.message}</b></p>
          <p className="muted">Held at {done.hold.site} until {new Date(done.hold.expires_at).toLocaleString()}.</p>
          <p className="row"><Link to={`/p/${token}/deals`}>{R.seeDeals}</Link><button className="right" onClick={onClose}>{R.close}</button></p>
        </>
      ) : (
        <form onSubmit={submit}>
          <label>{R.customer}<input required value={customer} onChange={e => setCustomer(e.target.value)} autoFocus /></label>
          <label>{M.start}<input type="date" required value={start} onChange={e => setStart(e.target.value)} /></label>
          <label>{M.weeks}<input type="number" min={1} required value={weeks} onChange={e => setWeeks(Number(e.target.value))} /></label>
          {refusal && <p className="error" role="alert">{refusal}</p>}
          <p className="row"><button type="button" onClick={onClose}>{R.cancel}</button>
            <button className="primary right" disabled={busy}>{R.confirm}</button></p>
        </form>
      )}
    </dialog>
  )
}
