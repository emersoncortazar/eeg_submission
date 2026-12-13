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
import { useCellLabels } from '../hig'
import './pages.css'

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
  useCellLabels()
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
    <div className="hig page">
      <header className="page-head"><h1>{S.title}</h1><p className="lead">{S.what}</p></header>
      {!atDesk && <p className="card">{S.lookOnly} <Link to="/desk">{W.home.team}</Link></p>}
      {atDesk && <form className="card" onSubmit={submit}>
        <h2>{S.sendTitle}</h2>
        <div className="choice-picks" role="group" aria-label={S.kind}>
          {(['answer', 'train'] as const).map(k => (
            <button type="button" key={k} aria-pressed={kind === k} onClick={() => setKind(k)}>
              <b>{k === 'answer' ? S.answer : S.train}</b><span>{k === 'answer' ? S.answerHint : S.trainHint}</span>
            </button>
          ))}
        </div>
        {kind === 'answer' ? (
          <div className="form-grid">
            <label className="wide">{S.question}
              <input required value={prompt} onChange={e => setPrompt(e.target.value)} maxLength={2000} /></label>
            <label>{S.howFast}
              <select value={feel} onChange={e => setFeel(e.target.value)}>
                {Object.entries(LIMITS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select></label>
          </div>
        ) : (
          <div className="form-grid">
            <label>{S.howLong}
              <select value={seconds} onChange={e => setSeconds(Number(e.target.value))}>
                {[15, 30, 60, 120].map(s => <option key={s} value={s}>{s} {W.desk.seconds}</option>)}
              </select></label>
          </div>
        )}
        <div className="form-actions">
          <label className="inline">{S.copies}
            <select value={copies} onChange={e => setCopies(Number(e.target.value))}>
              {[1, 2, 3, 5, 10].map(n => <option key={n} value={n}>{n}</option>)}
            </select></label>
          <button className="primary right" disabled={busy}>{copies === 1 ? S.go : `${S.goMany} ${copies}`}</button>
        </div>
        {problem && <p className="error" role="alert">{problem}</p>}
      </form>}
      {kind === 'answer' && <WhichMachine feel={feel} />}

      {error && <p className="error" role="alert">{error}</p>}
      {data && jobs.length === 0 && <p className="card empty">{S.empty}</p>}
      {jobs.length > 0 && (
        <>
          <h2 className="section-title">{S.listTitle}</h2>
          <div className="desk-stats" role="status">
            {([[S.waiting, count('waiting')], [S.running, count('sent') + count('running')], [S.done, count('done')], [S.failed, count('failed')]] as const)
              .map(([label, n]) => <div key={label} className="card"><span className="muted">{label}</span><b>{n}</b><span className="muted small">{S.jobsWord}</span></div>)}
          </div>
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
    </div>
  )
}
