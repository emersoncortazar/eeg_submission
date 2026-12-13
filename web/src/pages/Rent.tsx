// The visitor approves an hourly rate before a laptop receives any text.
import { useEffect, useMemo, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ApiError, getRental, startRental, rentalJob, returnRental } from '../api'
import { LaptopQuote, RateComparison, SessionCost, useOffer } from '../components/LaptopQuote'
import { chipName, timeLeft } from '../format'
import { compareRates, dollars, heldSeconds, requirements } from '../laptop'
import type { Task } from '../laptop'
import type { LaptopSpeed, Rental } from '../types'
import { tabValue } from '../tabValue'
import { W } from '../words'
import '../hig.css'
import './rent.css'

const R = W.rent
const TASKS = Object.keys(R.tasks) as Task[]
const SPEEDS: LaptopSpeed[] = ['any', 'relaxed', 'normal', 'fast']
const rentalToken = tabValue('vitals-rental')
const n = (x: number) => x.toLocaleString('en-US')
const message = (e: unknown) => e instanceof Error ? e.message : W.errors.generic

export function Rent() {
  const [params] = useSearchParams()
  const [task, setTask] = useState<Task>(params.get('task') === 'train' ? 'train' : 'ask')
  const [drafts, setDrafts] = useState<Partial<Record<Task, string>>>({})
  const [seconds, setSeconds] = useState(10)
  const [model, setModel] = useState('')
  const [feel, setFeel] = useState<LaptopSpeed>('any')
  const [swap, setSwap] = useState(false)
  const [refresh, setRefresh] = useState(0)
  const [rental, setRental] = useState<Rental | null>(null)
  const [token, setToken] = useState(rentalToken.read)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [pollError, setPollError] = useState<string | null>(null)
  const [now, setNow] = useState(Date.now())
  const pending = useRef(false)
  const ended = rental?.ended ?? false
  const open = rental && !ended
  const lock = rental?.quote
  const current = lock?.kind === 'train' ? 'train' : lock && task === 'train' ? 'ask' : task
  const text = drafts[current] ?? ''
  const setText = (value: string) => setDrafts(prev => ({ ...prev, [current]: value }))
  const training = current === 'train'
  const running = open && rental.jobs.some(j => !['stopped', 'failed'].includes(j.status))
  const need = useMemo(() => token ? null : requirements(current, seconds, model, feel), [token, current, seconds, model, feel])
  const check = useOffer(need, refresh)
  const terms = check.data?.best?.quote
  const comparison = check.data ? compareRates(check.data) : null
  const models = check.data?.models ?? []
  const retry = () => setRefresh(i => i + 1)

  useEffect(() => {
    if (!token || ended || busy) return
    let on = true, timer: number
    const look = async () => {
      try {
        const r = await getRental(token)
        if (on && !pending.current) { setRental(r); setPollError(null); setNow(Date.now()) }
      } catch (e) {
        if (!on || pending.current) return
        if (e instanceof ApiError && e.code === 'no_rental') {
          rentalToken.write(null); setToken(null); setRental(null); setError(R.expired); setPollError(null)
          return
        }
        setPollError(message(e))
      }
      if (on) timer = window.setTimeout(look, 1000)
    }
    void look()
    return () => { on = false; window.clearTimeout(timer) }
  }, [token, ended, busy])

  function forget() {
    rentalToken.write(null); setToken(null); setRental(null); setError(null)
    setPollError(null); setDrafts({}); setSwap(false); setModel(''); setFeel('any')
  }

  async function act(what: () => Promise<Rental>) {
    if (pending.current) return
    pending.current = true
    setBusy(true); setError(null)
    try {
      const r = await what()
      rentalToken.write(r.token)
      setRental(r); setToken(r.token); setNow(Date.now()); setDrafts({}); setPollError(null)
    } catch (e) {
      setError(message(e))
      if (e instanceof ApiError && e.code === 'quote_changed') { retry(); setSwap(false) }
    } finally { pending.current = false; setBusy(false) }
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (busy || running || ended || pollError || (!training && !text.trim())) return
    const job = current === 'train' ? { kind: 'train', seconds } : { kind: 'answer', prompt: R.before[current] + text.trim() }
    if (open) void act(() => rentalJob(rental.token, job))
    else if (!token && terms && !check.review) void act(() => startRental(job, terms, swap))
  }
  const m = rental?.machine, live = m?.live ?? {}
  const gpu = m && chipName(m.specs.graphics ?? (m.via === 'browser' ? m.chip : null))
  const facts = m ? [gpu ?? m.specs.processor ?? m.chip, m.memory_gb !== null ? `${m.memory_gb} GB` : m.specs.memory_about_gb && `${W.now.about} ${m.specs.memory_about_gb} GB`,
    m.specs.cores && `${m.specs.cores} ${W.recommend.cores}`, lock?.model_id].filter(Boolean) : []
  const change = () => { setError(null); setSwap(false) }
  return (
    <div className="rent hig">
      <h1>{R.title}</h1>
      {!token && <p className="muted">{R.what}</p>}
      {token && !rental && <p role="status">{R.reconnect}</p>}
      {pollError && <p className="error" role="alert">{pollError} {R.waiting}</p>}

      {rental && m && (
        <section className="card rented">
          <div>
            <span className="muted">{ended ? R.hadBest : R.best}</span>
            <h2>{m.name}</h2>
            <p>{facts.join(' · ')}</p>
            <p className="muted">{rental.reason}</p>
            {rental.note && <p className="note">{rental.note}</p>}
            {open && <p className="row"><span>{R.left} <b>{timeLeft(rental.ends_at, now) ?? '0 s'}</b></span>
              <button className="right" disabled={busy} onClick={() => void act(() => returnRental(rental.token))}>{R.giveBack}</button></p>}
            {ended && <button className="primary" onClick={forget}>{R.again}</button>}
          </div>
          {lock && <div><SessionCost terms={lock} held={rental.ended_at ? heldSeconds(lock, rental.started_at, rental.ended_at) : undefined} />
            <p className="muted">{R.demo}</p></div>}
        </section>
      )}

      {!ended && (!token || rental) && (
        <form className={`card laptop-form${open ? ' follow-up' : ''}`} onSubmit={submit}>
          <div className="laptop-input">
            <h3>{open ? R.more : R.choose}</h3>
            {lock?.kind !== 'train' && <div className="task-picks" role="group" aria-label={R.choose}>
              {TASKS.filter(t => !lock || t !== 'train').map(t =>
                <button type="button" key={t} disabled={busy} aria-pressed={current === t} onClick={() => {
                  if (t !== current) { setTask(t); change() }
                }}>{R.tasks[t]}</button>)}
            </div>}
            {current === 'train' ? (
              <>
                <p>{R.training}</p>
                <label>{W.send.howLong}
                  <select value={seconds} disabled={busy} onChange={e => { setSeconds(Number(e.target.value)); change() }}>
                    {[5, 10, 15, 30, 60].map(s => <option key={s} value={s}>{s} {W.desk.seconds}</option>)}
                  </select>
                </label>
              </>
            ) : (
              <>
                <label>{R.labels[current]}
                  <textarea required rows={3} maxLength={600} value={text} disabled={busy} onChange={e => setText(e.target.value)} placeholder={R.examples[current]} />
                </label>
                <div className="example-row">
                  <button type="button" disabled={busy || !!text.trim()} onClick={() => setText(R.examples[current])}>{R.example}</button>
                  <p className="muted">{R.privacy}</p>
                </div>
                {!open && <div className="laptop-fields">
                  <label>{R.model}
                    <select value={model} disabled={busy} onChange={e => { setModel(e.target.value); change() }}>
                      <option value="">{R.auto}</option>
                      {model && !models.includes(model) && <option value={model}>{model}</option>}
                      {models.map(id => <option key={id}>{id}</option>)}
                    </select>
                  </label>
                  <label>{R.speed}
                    <select value={feel} disabled={busy} onChange={e => { setFeel(e.target.value as LaptopSpeed); change() }}>
                      {SPEEDS.map(s => <option key={s} value={s}>{s === 'any' ? R.any : W.feel[s]}</option>)}
                    </select>
                    {check.data?.limits_ms[feel] && <small>{check.data.limits_ms[feel]} {R.ms}</small>}
                  </label>
                </div>}
              </>
            )}
            {!open && terms && comparison && <RateComparison comparison={comparison} terms={terms} />}
          </div>
          <div className="laptop-output">
            {!open && <LaptopQuote check={check} comparison={comparison} swap={swap} onSwap={setSwap} retry={retry}
              onPreview={training || busy ? undefined : () => { setSeconds(10); setTask('train'); change() }} />}
            {error && <p className="error" role="alert">{error}</p>}
            {(open || terms) && <button className="primary laptop-start" disabled={busy || !!running || !!pollError || (!open && !!check.review) || (!training && !text.trim())}>
              {busy ? R.loading : running ? R.running : open ? R.run : `${R.go} · ${dollars(terms!.price_per_hour)} ${R.perHour}`}
            </button>}
          </div>
        </form>
      )}
      {!token && <p className="muted">{R.cloud} <Link to="/lightning">{R.openCloud}</Link></p>}

      {rental?.jobs.map(j => {
        const done = j.status === 'stopped', now = !rental.ended && !done && j.status !== 'failed'
        return (
          <section className="card" key={j.id}>
            <p><span className={`pill ${done ? 'done' : now ? 'running' : 'failed'}`}>{done ? W.send.done : now ? (j.status === 'queued' ? W.send.sent : W.send.running) : W.send.failed}</span>
              {' '}<b>{j.kind === 'train' ? `${W.send.train}, ${j.seconds} ${W.desk.seconds}` : j.prompt}</b></p>
            {now && j.kind === 'train' && live.steps_per_s !== undefined && (
              <>
                <p className="speed"><b>{n(Math.round(live.steps_per_s))}</b> {W.now.steps} <span className="tag">{R.measured}</span></p>
                <progress value={live.seconds_done ?? 0} max={live.seconds_total ?? j.seconds ?? 1} />
                {live.error !== undefined && <p className="muted">{W.now.error}: {live.error < 0.0001 ? W.now.tiny : live.error}</p>}
              </>
            )}
            {j.reply && <pre className="reply">{j.reply}</pre>}
            {done && j.tokens_per_s !== null && <p className="muted">{j.tokens_per_s} {W.now.tokens} <span className="tag">{R.measured}</span> · {j.model_id}</p>}
            {done && j.steps_per_s !== null && <p>{n(Math.round(j.steps_per_s))} {W.now.steps} <span className="tag">{R.measured}</span></p>}
            {j.note && (j.kind === 'train' || !done) && <p className="muted">{j.note}</p>}
          </section>
        )
      })}
    </div>
  )
}
