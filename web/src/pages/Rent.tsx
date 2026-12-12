// Rent a computer: say what to run, and the best free one is picked, rented and put to work. One button.
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { getRental, rentBest, rentalJob, returnRental } from '../api'
import { chipName, timeLeft } from '../format'
import type { Rental } from '../types'
import { W } from '../words'

const R = W.rent
type Task = keyof typeof R.tasks
const TASKS = Object.keys(R.tasks) as Task[]
const KEY = 'vitals-rental'
const n = (x: number) => x.toLocaleString('en-US')

/** What is sent for each task. All but training are a question for the model, with a short instruction in front. */
function body(task: Task, text: string, seconds: number): Record<string, unknown> {
  return task === 'train' ? { kind: 'train', seconds } : { kind: 'answer', prompt: R.before[task] + text.trim() }
}

export function Rent({ inside = false }: { inside?: boolean }) {
  const [task, setTask] = useState<Task>('ask')
  const [text, setText] = useState('')
  const [seconds, setSeconds] = useState(15)
  const [rental, setRental] = useState<Rental | null>(null)
  const [token, setToken] = useState(() => sessionStorage.getItem(KEY))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [now, setNow] = useState(Date.now())

  const ended = rental?.ended ?? false
  useEffect(() => {
    if (!token || ended) return
    let on = true
    const look = () => { setNow(Date.now()); getRental(token).then(r => { if (on) setRental(r) }, () => {}) }
    look()
    const t = setInterval(look, 1000)
    return () => { on = false; clearInterval(t) }
  }, [token, ended])

  const keep = (r: Rental) => { sessionStorage.setItem(KEY, r.token); setToken(r.token); setRental(r) }
  const forget = () => { sessionStorage.removeItem(KEY); setToken(null); setRental(null) }
  async function act(what: () => Promise<Rental>) {
    setBusy(true); setError(null)
    try { keep(await what()) } catch (e) { setError(e instanceof Error ? e.message : W.errors.generic) } finally { setBusy(false) }
  }
  const open = rental && !rental.ended
  const running = open && rental.jobs.some(j => !['stopped', 'failed'].includes(j.status))
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const b = body(task, text, seconds)
    void act(() => open ? rentalJob(rental.token, b) : rentBest(b))
  }
  const m = rental?.machine, live = m?.live ?? {}
  const gpu = m && chipName(m.specs.graphics ?? (m.via === 'browser' ? m.chip : null))
  const facts = m ? [gpu ?? m.specs.processor ?? m.chip, m.memory_gb !== null ? `${m.memory_gb} GB` : m.specs.memory_about_gb && `${W.now.about} ${m.specs.memory_about_gb} GB`,
    m.specs.cores && `${m.specs.cores} ${W.recommend.cores}`].filter(Boolean) : []

  return (
    <div className="rent">
      {inside ? <h2 className="big">{R.title}</h2> : <h1>{R.title}</h1>}
      <p className="muted">{R.what}</p>

      {rental && m && (
        <section className="card" aria-live="polite">
          <p className="muted">{rental.ended ? R.hadBest : R.best}</p>
          <h2>{m.name}</h2>
          <p>{facts.join(' · ')}</p>
          <p className="muted">{rental.reason}</p>
          {rental.note && <p className="note">{rental.note}</p>}
          {open && (
            <p className="row"><span>{R.left}: <b>{timeLeft(rental.ends_at, now) ?? '0 s'}</b></span>
              <button className="right" disabled={busy} onClick={() => void act(() => returnRental(rental.token))}>{R.giveBack}</button></p>
          )}
          {rental.ended && <button className="primary" onClick={forget}>{R.again}</button>}
        </section>
      )}

      {!rental?.ended && (
        <form className="card" onSubmit={submit}>
          <h2>{open ? R.more : R.choose}</h2>
          <div className="tabs" role="group" aria-label={R.choose}>
            {TASKS.map(t => <button type="button" key={t} aria-pressed={task === t} aria-selected={task === t} onClick={() => setTask(t)}>{R.tasks[t]}</button>)}
          </div>
          {task === 'train' ? (
            <label>{W.send.howLong}
              <select value={seconds} onChange={e => setSeconds(Number(e.target.value))}>
                {[15, 30, 60].map(s => <option key={s} value={s}>{s} {W.desk.seconds}</option>)}
              </select></label>
          ) : (
            <label>{R.labels[task]}
              <textarea required rows={3} maxLength={1800} value={text} onChange={e => setText(e.target.value)} placeholder={R.examples[task]} /></label>
          )}
          <button className="primary big-button" disabled={busy || Boolean(running)}>{running ? R.running : open ? R.run : R.go}</button>
          {error && <p className="error" role="alert">{error}</p>}
        </form>
      )}

      {rental?.jobs.map(j => {
        const done = j.status === 'stopped', now = !done && j.status !== 'failed'
        return (
          <section className="card" key={j.id}>
            <p><span className={`pill ${done ? 'done' : now ? 'running' : 'failed'}`}>{done ? W.send.done : now ? (j.status === 'queued' ? W.send.sent : W.send.running) : W.send.failed}</span>
              {' '}<b>{j.kind === 'train' ? `${W.send.train}, ${j.seconds} ${W.desk.seconds}` : j.prompt}</b></p>
            {now && j.kind === 'train' && live.steps_per_s !== undefined && (
              <>
                <p className="speed"><b>{n(Math.round(live.steps_per_s))}</b> {W.now.steps} <span className="tag">measured</span></p>
                <progress value={live.seconds_done ?? 0} max={live.seconds_total ?? j.seconds ?? 1} />
                {live.error !== undefined && <p className="muted">{W.now.error}: {live.error < 0.0001 ? W.now.tiny : live.error}</p>}
              </>
            )}
            {j.reply && <pre className="reply">{j.reply}</pre>}
            {done && j.tokens_per_s !== null && <p className="muted">{j.tokens_per_s} {W.now.tokens} <span className="tag">measured</span> · {j.model_id}</p>}
            {done && j.steps_per_s !== null && <p>{n(Math.round(j.steps_per_s))} {W.now.steps} <span className="tag">measured</span></p>}
            {j.note && (j.kind === 'train' || !done) && <p className="muted">{j.note}</p>}
          </section>
        )
      })}
    </div>
  )
}
