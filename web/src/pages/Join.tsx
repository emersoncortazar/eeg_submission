// Opens from the join link or its QR code. Puts this laptop on the board from its browser in a few
// seconds, then offers the one command that lets it run real jobs.
import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ApiError, jobNext, jobReport, joinBeat, joinMachine, serverAddress } from '../api'
import { trainTask } from '../train'
import type { TrainResult } from '../train'
import { joinCommand } from '../join'
import { W } from '../words'

const J = W.join

/** The graphics chip's name as the browser reports it, or null. Never a guess. */
function gpuName(): string | null {
  try {
    const gl = document.createElement('canvas').getContext('webgl')
    const ext = gl?.getExtension('WEBGL_debug_renderer_info')
    const name = ext && gl ? String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : ''
    return name.trim() || null
  } catch { return null }
}
const system = (): string | null =>
  (navigator as Navigator & { userAgentData?: { platform?: string } }).userAgentData?.platform || navigator.platform || null
const isWindows = () => /win/i.test(system() ?? '')

export function Join() {
  const [params] = useSearchParams()
  const code = params.get('code') ?? ''
  const [name, setName] = useState(params.get('name') ?? '')
  const [joined, setJoined] = useState<{ id: number; chip: string | null } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [lost, setLost] = useState(false)
  const [copied, setCopied] = useState(false)
  const token = useRef<string | null>(null)
  const [speed, setSpeed] = useState<number | null>(null)          // steps a second while a task runs
  const [last, setLast] = useState<TrainResult | null>(null)
  const running = useRef<{ id: number; stop: boolean } | null>(null)

  async function join(as: string) {
    setError(null)
    const chip = gpuName()
    try {
      const got = await joinMachine({
        name: as, join_code: code, via: 'browser', chip, os: system() ? `Browser on ${system()}` : 'Browser',
        memory_gb: null,       // a browser only gives a rounded, capped figure, so it is reported as unknown
        has_nvidia: false, models_available: [],
      })
      token.current = got.agent_token
      setJoined({ id: got.machine_id, chip })
    } catch (e) { setError(e instanceof ApiError ? e.message : W.errors.generic) }
  }

  // A link that already carries a name joins by itself.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { const n = params.get('name'); if (code && n) void join(n) }, [])

  useEffect(() => {
    if (!joined) return
    const beat = () => {
      if (token.current) joinBeat(token.current, running.current ? 'training' : 'idle', running.current?.id ?? null)
        .then(() => setLost(false), () => setLost(true))
    }
    // Ask for work every few seconds. The only work a tab does is the training task written in this page.
    const work = async () => {
      const agent = token.current
      if (!agent) return
      const job = await jobNext(agent).then(r => r.job, () => null)
      if (!job) return
      if (job.kind === 'stop') { if (running.current?.id === job.id) running.current.stop = true; return }
      if (job.kind !== 'train' || typeof job.seconds !== 'number' || running.current) {
        void jobReport(agent, job.id, { status: 'failed', note: W.join.cannotServe }).catch(() => {})
        return
      }
      const mine = running.current = { id: job.id, stop: false }
      beat()
      await jobReport(agent, job.id, { status: 'running' }).catch(() => {})
      try {
        const got = await trainTask(job.seconds, () => mine.stop, setSpeed)
        setLast(got)
        await jobReport(agent, job.id, { status: 'stopped', steps_per_s: got.steps_per_s,
          note: `in a browser tab on the processor, ${got.steps} steps, error ${got.loss_start} to ${got.loss_end}` })
      } catch {
        await jobReport(agent, job.id, { status: 'failed', note: 'The training task failed in the browser.' }).catch(() => {})
      } finally { running.current = null; setSpeed(null); beat() }
    }
    beat()
    const t = setInterval(beat, 5000), w = setInterval(() => void work(), 2000)
    return () => { clearInterval(t); clearInterval(w) }
  }, [joined])

  const submit = (e: FormEvent) => { e.preventDefault(); if (name.trim()) void join(name.trim()) }
  const command = joinCommand(serverAddress(), code, name.trim() || J.yourName, isWindows())
  const copy = () => navigator.clipboard.writeText(command).then(() => setCopied(true), () => setError(command))

  if (!code) return <div className="card narrow"><h1>{J.title}</h1><p>{J.noCode}</p></div>
  return (
    <div className="join">
      {!joined ? (
        <form className="card" onSubmit={submit}>
          <h1>{J.title}</h1>
          <p className="muted">{J.what}</p>
          <label>{J.whose}<input required value={name} onChange={e => setName(e.target.value)} placeholder={J.example} autoFocus /></label>
          <button className="primary big-button">{J.go}</button>
          {error && <p className="error" role="alert">{error}</p>}
        </form>
      ) : (
        <div className="card" role="status">
          <h1>{lost ? J.lost : J.done}</h1>
          <p><b>{name}</b> {J.is} {joined.id}.</p>
          <dl className="facts">
            <div><dt>{J.chip}</dt><dd>{joined.chip ?? W.desk.unknown}</dd></div>
            <div><dt>{J.system}</dt><dd>{system() ?? W.desk.unknown}</dd></div>
            <div><dt>{J.memory}</dt><dd>{W.desk.unknown}</dd></div>
          </dl>
          <p className="task" aria-live="polite">
            {speed !== null ? <><b>{J.training}.</b> {speed.toLocaleString('en-US')} {J.stepsPerS}</> : J.waiting}
          </p>
          {last && (
            <p className="muted">{J.lastRun}: {Math.round(last.steps_per_s).toLocaleString('en-US')} {J.stepsPerS} for {last.seconds} s,
              {' '}{J.errorWent} {last.loss_start} {J.to} {last.loss_end}.</p>
          )}
          <p className="note">{J.keepOpen}</p>
        </div>
      )}
      <div className="card">
        <h2>{J.realTitle}</h2>
        <p className="muted">{J.realWhat}</p>
        <ol>
          <li>{J.step1} <a href="https://ollama.com/download" target="_blank" rel="noreferrer">ollama.com/download</a></li>
          <li>{J.step2} <code>ollama pull llama3.2:1b</code></li>
          <li>{J.step3}{isWindows() ? J.inPowerShell : J.inTerminal}</li>
        </ol>
        <pre className="command">{command}</pre>
        <p className="row"><button onClick={copy}>{copied ? W.desk.copied : J.copy}</button>
          <span className="muted">{J.needsPython}</span></p>
        <p className="muted">{J.safe}</p>
      </div>
    </div>
  )
}
