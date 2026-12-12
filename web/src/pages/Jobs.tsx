// Send a job to the data center. The dispatcher chooses the machine, the job runs there, and the result comes back.
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { listJobs, sendJobs } from '../api'
import { useAtDesk } from '../components/Layout'
import { WhichMachine } from '../components/WhichMachine'
import { clock } from '../format'
import type { SentJob } from '../types'
import { useLoad } from '../useLoad'
import { W } from '../words'

const S = W.send
const LIMITS: Record<string, string> = { any: S.any, relaxed: S.relaxed, normal: S.normal, fast: S.fast }

function state(j: SentJob): [string, string] {
  if (j.status === 'waiting') return ['waiting', S.waiting]
  if (j.status === 'queued' || j.status === 'sent') return ['sent', S.sent]
  if (j.status === 'running' || j.status === 'loading') return ['running', S.running]
  if (j.status === 'stopped') return ['done', S.done]
  return ['failed', S.failed]
}

export function Jobs() {
  const atDesk = useAtDesk()
  const [tick, setTick] = useState(0)
  const { data, error } = useLoad(listJobs, [tick], 1500)
  const [kind, setKind] = useState<'answer' | 'train'>('answer')
  const [prompt, setPrompt] = useState('')
  const [feel, setFeel] = useState('any')
  const [seconds, setSeconds] = useState(30)
  const [copies, setCopies] = useState(1)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setProblem(null)
    try {
      await sendJobs(kind === 'answer' ? { kind, prompt, feel, copies } : { kind, seconds, copies })
      setTick(t => t + 1)
    } catch (err) { setProblem(err instanceof Error ? err.message : W.errors.generic) }
    finally { setBusy(false) }
  }

  const jobs = data?.jobs ?? []
  const count = (k: string) => jobs.filter(j => state(j)[0] === k).length
  return (
    <>
      <h1>{S.title}</h1>
      <p className="muted">{S.what}</p>
      {!atDesk && <p className="card">{S.lookOnly} <Link to="/desk">{W.home.team}</Link></p>}
      {atDesk && <form className="card" onSubmit={submit}>
        <fieldset className="switch plain">
          <legend>{S.kind}</legend>
          {(['answer', 'train'] as const).map(k => (
            <label key={k} className="check">
              <input type="radio" name="kind" checked={kind === k} onChange={() => setKind(k)} />
              <span><b>{k === 'answer' ? S.answer : S.train}</b> <span className="muted">{k === 'answer' ? S.answerHint : S.trainHint}</span></span>
            </label>
          ))}
        </fieldset>
        {kind === 'answer' ? (
          <div className="grid">
            <label className="wide">{S.question}
              <input required value={prompt} onChange={e => setPrompt(e.target.value)} maxLength={2000} /></label>
            <label>{S.howFast}
              <select value={feel} onChange={e => setFeel(e.target.value)}>
                {Object.entries(LIMITS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select></label>
          </div>
        ) : (
          <div className="grid">
            <label>{S.howLong}
              <select value={seconds} onChange={e => setSeconds(Number(e.target.value))}>
                {[15, 30, 60, 120].map(s => <option key={s} value={s}>{s} {W.desk.seconds}</option>)}
              </select></label>
          </div>
        )}
        <p className="row">
          <label className="inline">{S.copies}
            <select value={copies} onChange={e => setCopies(Number(e.target.value))}>
              {[1, 2, 3, 5, 10].map(n => <option key={n} value={n}>{n}</option>)}
            </select></label>
          <button className="primary right" disabled={busy}>{copies === 1 ? S.go : `${S.goMany} ${copies}`}</button>
        </p>
        {problem && <p className="error" role="alert">{problem}</p>}
      </form>}
      {kind === 'answer' && <WhichMachine feel={feel} />}

      {error && <p className="error" role="alert">{error}</p>}
      {data && jobs.length === 0 && <p className="card empty">{S.empty}</p>}
      {jobs.length > 0 && (
        <>
          <p className="legend" role="status">
            <span><b>{count('waiting')}</b> {S.waiting.toLowerCase()}</span>
            <span><b>{count('sent') + count('running')}</b> {S.running.toLowerCase()}</span>
            <span><b>{count('done')}</b> {S.done.toLowerCase()}</span>
            {count('failed') > 0 && <span><b>{count('failed')}</b> {S.failed.toLowerCase()}</span>}
          </p>
          <div className="scroll"><table className="jobs">
            <thead><tr><th>#</th><th>{S.colJob}</th><th>{S.colState}</th><th>{S.colMachine}</th><th>{S.colResult}</th></tr></thead>
            <tbody>{jobs.map(j => {
              const [k, label] = state(j)
              return (
                <tr key={j.id}>
                  <td className="n">{j.id}</td>
                  <td>{j.kind === 'answer' ? <>{j.prompt}{j.target_ms != null && <><br /><span className="muted">{S.limit} {j.target_ms} ms</span></>}</>
                    : <>{S.train} {j.seconds} {W.desk.seconds}</>}
                    <br /><span className="muted">{clock(j.created_at)}</span></td>
                  <td><span className={'pill ' + k}>{label}</span></td>
                  <td>{j.machine ? <><b>{j.machine}</b>{j.model_id && j.kind === 'answer' && <span className="muted"> · {j.model_id}</span>}
                    <br /><span className="muted">{j.reason}</span></> : <span className="muted">{j.note}</span>}</td>
                  <td>{k === 'done' && j.kind === 'answer' && <>{j.reply}
                      {j.tokens_per_s != null && <><br /><span className="muted">{j.tokens_per_s} {W.join.tokensPerS} <span className="tag">measured</span></span></>}</>}
                    {k === 'done' && j.kind === 'train' && j.steps_per_s != null && <>{Math.round(j.steps_per_s).toLocaleString('en-US')} {W.desk.stepsPerS}
                      {' '}<span className="tag">measured</span><br /><span className="muted">{j.note}</span></>}
                    {k === 'failed' && <span className="flag">{j.note}</span>}</td>
                </tr>
              )
            })}</tbody>
          </table></div>
        </>
      )}
    </>
  )
}
