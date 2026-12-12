// Opens from the join link or its QR code. One click puts this laptop on the board, downloads a small model
// into the browser, and tests its speed, so it can run real jobs with nothing installed and no command typed.
// Someone on a slow connection can join without the download and run training tasks only.
import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { ApiError, jobNext, jobReport, joinBeat, joinLeave, joinMachine, postMeasurement, serverAddress } from '../api'
import type { AgentJob } from '../api'
import { screenOn, steady } from '../awake'
import { chipName } from '../format'
import { joinCommand } from '../join'
import { BROWSER_MODEL, cannotServe, generate, isLoaded, loadModel, speedTest } from '../serve'
import { trainTask } from '../train'
import { trainOnGpu } from '../trainGpu'
import type { TrainProgress, TrainResult } from '../train'
import { W } from '../words'

const J = W.join
const TRY_MAX_CHARS = 500, TRY_MAX_TOKENS = 200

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
/** A rounded figure with an upper limit, from Chrome and Edge only. Shown as an estimate, never used to decide what fits. */
const memoryAbout = () => (navigator as Navigator & { deviceMemory?: number }).deviceMemory ?? null
const isWindows = () => /win/i.test(system() ?? '')

type Phase = 'none' | 'downloading' | 'testing' | 'ready'
type Doing = { kind: 'train' | 'serve' | 'busy'; id: number | null; stop: boolean }

export function Join() {
  const [params] = useSearchParams()
  const go = useNavigate()
  const accepted = (useLocation().state as { accepted?: boolean } | null)?.accepted === true   // pressed the button that says what it downloads
  const code = params.get('code') ?? ''
  const [name, setName] = useState(params.get('name') ?? '')
  const [joined, setJoined] = useState<{ id: number; chip: string | null } | null>(null)
  const [joining, setJoining] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [lost, setLost] = useState(false)
  const [copied, setCopied] = useState(false)
  const [phase, setPhase] = useState<Phase>('none')
  const [progress, setProgress] = useState<{ fraction: number; text: string } | null>(null)
  const [lines, setLines] = useState<string[]>([])
  const [speed, setSpeed] = useState<number | null>(null)          // steps a second while a training task runs
  const [lastTrain, setLastTrain] = useState<TrainResult | null>(null)
  const [serving, setServing] = useState(false)
  const progressNow = useRef<(TrainProgress & { runs_on: 'gpu' | 'processor' }) | null>(null)   // sent with each heartbeat
  const lastSpeed = useRef<number | null>(null)            // tokens a second of the latest answer
  const token = useRef<string | null>(null)
  const joinedAs = useRef('')
  const doing = useRef<Doing | null>(null)        // the one thing this tab is doing right now
  const serveJob = useRef<number | null>(null)    // the deal's serve job while the model is answering for it
  const say = (line: string) => setLines(l => [...l.slice(-4), line])

  async function register(as: string, models: string[]) {
    const chip = gpuName()
    const got = await joinMachine({
      name: as, join_code: code, via: 'browser', chip, os: system() ? `Browser on ${system()}` : 'Browser',
      memory_gb: null,       // a browser only gives a rounded, capped figure, so it is reported as unknown
      has_nvidia: false, models_available: models,
      specs: { graphics: chip, cores: navigator.hardwareConcurrency || null, memory_about_gb: memoryAbout() },
    })
    token.current = got.agent_token
    joinedAs.current = as
    setJoined({ id: got.machine_id, chip })
  }
  /** Joins, and with the owner's click also gets the model. A reload of this page then comes back by itself. */
  const join = async (as: string, withModel: boolean) => {
    if (joining) return
    setError(null); setJoining(true)
    try {
      await register(as, [])
      go(`/join?code=${encodeURIComponent(code)}&name=${encodeURIComponent(as)}`, { replace: true, state: { accepted: withModel } })
    } catch (e) {
      return setError(e instanceof ApiError ? e.message : W.errors.generic)
    } finally { setJoining(false) }
    if (withModel) await goReal()
  }

  // A link that already carries a name joins by itself. It downloads nothing unless the owner pressed the button.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { const n = params.get('name'); if (code && n) void join(n, accepted) }, [])

  const status = () => doing.current?.kind === 'train' ? 'training' : doing.current?.id != null ? 'running' : phase === 'downloading' ? 'loading'
    : phase === 'testing' ? 'testing' : serveJob.current !== null ? 'running' : 'idle'
  const statusRef = useRef(status)
  statusRef.current = status
  const beat = () => {
    if (token.current) joinBeat(token.current, statusRef.current(), doing.current?.id ?? serveJob.current, lastSpeed.current,
      { ...(isLoaded() ? { runs_on: 'gpu' } : {}), ...progressNow.current, ...(lastSpeed.current ? { model: BROWSER_MODEL } : {}) })
      .then(() => setLost(false), () => setLost(true))
  }

  // The only work a tab does: the training task written in this page, and answering with the one model named in serve.ts.
  async function handle(agent: string, job: AgentJob) {
    const fail = (note: string) => jobReport(agent, job.id, { status: 'failed', note }).catch(() => {})
    if (job.kind === 'stop') {
      if (doing.current?.kind === 'train' && doing.current.id === job.id) doing.current.stop = true
      else if (serveJob.current === job.id) {
        serveJob.current = null; setServing(false)
        await jobReport(agent, job.id, { status: 'stopped' }).catch(() => {})
      }
      return
    }
    if (doing.current) return void fail('This laptop is busy with something else.')
    if (job.kind === 'train' && typeof job.seconds === 'number') {
      if (serveJob.current !== null) return void fail('This laptop is serving a model.')
      const mine = doing.current = { kind: 'train', id: job.id, stop: false }
      beat()
      await jobReport(agent, job.id, { status: 'running' }).catch(() => {})
      try {
        const told = (runs_on: 'gpu' | 'processor') => (p: TrainProgress) => { progressNow.current = { ...p, runs_on }; setSpeed(p.steps_per_s) }
        const onGpu = await trainOnGpu(job.seconds, () => mine.stop, told('gpu'))
        const got = onGpu ?? await trainTask(job.seconds, () => mine.stop, told('processor'))
        setLastTrain(got)
        await jobReport(agent, job.id, { status: 'stopped', steps_per_s: got.steps_per_s,
          note: `in a browser tab on the ${onGpu ? 'graphics chip' : 'processor'}, ${got.steps} steps, error ${got.loss_start} to ${got.loss_end}` })
      } catch { await fail('The training task failed in the browser.') }
      finally { doing.current = null; progressNow.current = null; setSpeed(null); beat() }
    } else if (job.kind === 'serve') {
      if (!isLoaded() || job.model_id !== BROWSER_MODEL) return void fail('That model is not loaded in this browser.')
      await jobReport(agent, job.id, { status: 'loading' }).catch(() => {})
      serveJob.current = job.id; setServing(true); beat()
      await jobReport(agent, job.id, { status: 'running' }).catch(() => {})
    } else if (job.kind === 'try') {
      if (serveJob.current === null || !isLoaded()) return void fail('Nothing is being served on this laptop.')
      doing.current = { kind: 'busy', id: null, stop: false }
      try {
        const a = await generate(String(job.prompt ?? '').slice(0, TRY_MAX_CHARS), TRY_MAX_TOKENS)
        lastSpeed.current = +a.tokens_per_s.toFixed(1)
        say(`${J.answered} ${a.tokens_per_s.toFixed(1)} ${J.tokensPerS}`)
        await jobReport(agent, job.id, { status: 'stopped', reply: a.text, tokens_per_s: +a.tokens_per_s.toFixed(1) })
      } catch { await fail('The model did not answer.') }
      finally { doing.current = null }
    } else if (job.kind === 'answer') {
      if (!isLoaded() || job.model_id !== BROWSER_MODEL) return void fail('That model is not loaded in this browser.')
      doing.current = { kind: 'busy', id: job.id, stop: false }
      beat()
      await jobReport(agent, job.id, { status: 'running' }).catch(() => {})
      try {
        const a = await generate(String(job.prompt ?? '').slice(0, 2000), TRY_MAX_TOKENS)
        lastSpeed.current = +a.tokens_per_s.toFixed(1)
        say(`${J.answered} ${a.tokens_per_s.toFixed(1)} ${J.tokensPerS}`)
        await jobReport(agent, job.id, { status: 'stopped', reply: a.text, tokens_per_s: +a.tokens_per_s.toFixed(1) })
      } catch { await fail('The model did not answer.') }
      finally { doing.current = null; beat() }
    } else await fail('That is not a kind of job a browser tab runs.')
  }

  useEffect(() => {
    if (!joined) return
    const work = async () => {
      const agent = token.current
      if (!agent) return
      const job = await jobNext(agent).then(r => r.job, () => null)
      if (job) await handle(agent, job)
    }
    beat()
    const stops = [steady(beat, 5000), steady(() => void work(), 2000), screenOn()]
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()             // the browser asks "Leave site?" before it closes the tab
    const leave = () => { if (token.current) joinLeave(token.current) }
    window.addEventListener('beforeunload', warn)
    window.addEventListener('pagehide', leave)
    return () => {
      stops.forEach(stop => stop())
      window.removeEventListener('beforeunload', warn); window.removeEventListener('pagehide', leave)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [joined])

  /** One click: download the model into this browser, test the laptop's speed, and tell the server it can serve. */
  async function goReal() {
    setError(null)
    const why = await cannotServe()
    if (why) return setError(why)
    doing.current = { kind: 'busy', id: null, stop: false }
    try {
      setPhase('downloading'); beat()
      await loadModel((fraction, text) => setProgress({ fraction, text }))
      setPhase('testing'); setProgress(null); beat()
      const agent = token.current!
      await speedTest(row => postMeasurement(agent, row), say)
      await register(joinedAs.current, [BROWSER_MODEL])      // the same machine, now with a model it can serve
      setPhase('ready')
    } catch (e) {
      setPhase('none'); setProgress(null)
      setError(e instanceof Error ? e.message : W.errors.generic)
    } finally { doing.current = null; beat() }
  }

  const submit = (e: FormEvent) => { e.preventDefault(); if (name.trim()) void join(name.trim(), true) }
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
          <button className="primary big-button" disabled={joining}>{joining ? J.joining : J.go}</button>
          <ul className="muted">{J.agree.map(s => <li key={s}>{s}</li>)}</ul>
          <button type="button" disabled={joining || !name.trim()} onClick={() => void join(name.trim(), false)}>{J.goLight}</button>
          {error && <p className="error" role="alert">{error}</p>}
        </form>
      ) : (
        <>
          <div className="card" role="status">
            <h1>{lost ? J.lost : J.done}</h1>
            <p><b>{name}</b> {J.is} {joined.id}.</p>
            <dl className="facts">
              <div><dt>{J.chip}</dt><dd>{chipName(joined.chip) ?? W.desk.unknown}</dd></div>
              <div><dt>{J.system}</dt><dd>{system() ?? W.desk.unknown}</dd></div>
              <div><dt>{J.memory}</dt><dd>{memoryAbout() ? `${W.now.about} ${memoryAbout()} GB` : W.desk.unknown}</dd></div>
            </dl>
            <p className="task" aria-live="polite">
              {speed !== null ? <><b>{J.training}.</b> {speed.toLocaleString('en-US')} {J.stepsPerS}</>
                : serving ? <b>{J.serving}</b> : J.waiting}
            </p>
            {lastTrain && (
              <p className="muted">{J.lastRun}: {Math.round(lastTrain.steps_per_s).toLocaleString('en-US')} {J.stepsPerS} for {lastTrain.seconds} s,
                {' '}{J.errorWent} {lastTrain.loss_start} {J.to} {lastTrain.loss_end}.</p>
            )}
            <p className="note">{phase === 'ready' ? J.keepOpenReady : J.keepOpen}</p>
          </div>

          <div className="card">
            <h2>{J.realTitle}</h2>
            {phase === 'none' && (
              <>
                <p className="muted">{J.realClickWhat}</p>
                <button className="primary big-button" onClick={() => void goReal()}>{J.realClick}</button>
              </>
            )}
            {phase === 'downloading' && (
              <>
                <p><b>{J.downloading}</b> {progress && `${Math.round(progress.fraction * 100)}%`}</p>
                <progress value={progress?.fraction ?? 0} max={1} />
                <p className="muted small">{progress?.text}</p>
              </>
            )}
            {phase === 'testing' && <p><b>{J.testing}</b></p>}
            {phase === 'ready' && <p><b>{J.ready}</b></p>}
            {lines.length > 0 && <ul className="muted">{lines.map((l, i) => <li key={i}>{l}</li>)}</ul>}
            {error && <p className="error" role="alert">{error}</p>}
          </div>
        </>
      )}

      <details className="card">
        <summary>{J.orCommand}</summary>
        <ol>
          <li>{J.step1} <a href="https://ollama.com/download" target="_blank" rel="noreferrer">ollama.com/download</a></li>
          <li>{J.step2} <code>ollama pull llama3.2:1b</code></li>
          <li>{J.step3}{isWindows() ? J.inPowerShell : J.inTerminal}</li>
        </ol>
        <pre className="command">{command}</pre>
        <p className="row"><button onClick={copy}>{copied ? W.desk.copied : J.copy}</button>
          <span className="muted">{J.needsPython}</span></p>
        <p className="muted">{J.safe}</p>
      </details>
    </div>
  )
}
