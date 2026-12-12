// For a question: every connected machine, its specs, and why it would or would not be chosen right now.
import { recommend } from '../api'
import { chipName } from '../format'
import type { Recommended } from '../types'
import { useLoad } from '../useLoad'
import { W } from '../words'

const R = W.recommend, N = W.now

const memory = (m: Recommended) => {
  const all = m.memory_gb !== null ? `${m.memory_gb} GB` : m.specs.memory_about_gb ? `${N.about} ${m.specs.memory_about_gb} GB` : N.unknown
  return m.free_gb !== null ? `${all}, ${m.free_gb} ${R.free}` : all
}

export function WhichMachine({ feel }: { feel: string }) {
  const { data, error } = useLoad(() => recommend(feel), [feel], 3000)
  return (
    <section className="card">
      <h2>{R.title}</h2>
      <p className="muted">{R.hint}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {data && data.machines.length === 0 && <p>{N.none}</p>}
      {data && data.machines.length > 0 && (
        <div className="scroll"><table>
          <thead><tr><th>{R.machine}</th><th>{N.graphics}</th><th>{N.memory}</th><th>{R.runsOn}</th><th>{R.speed}</th><th>{R.verdict}</th></tr></thead>
          <tbody>{data.machines.map(m => (
            <tr key={m.id} className={m.verdict === 'best' ? 'best' : undefined}>
              <td><b>{m.name}</b>{m.model_id && <><br /><span className="muted">{m.model_id}{m.needs_gb !== null && `, ${R.needs} ${m.needs_gb} GB`}</span></>}</td>
              <td>{chipName(m.specs.graphics ?? (m.via === 'browser' ? m.chip : null)) ?? m.specs.processor ?? m.chip ?? N.unknown}
                {m.specs.cores && <><br /><span className="muted">{m.specs.cores} {R.cores}</span></>}</td>
              <td>{memory(m)}</td>
              <td>{!m.model_id ? '' : m.live.runs_on === 'gpu' ? R.gpu : m.live.runs_on === 'processor' ? R.cpu : N.unknown}</td>
              <td>{m.tokens_per_s !== null && <>{m.tokens_per_s} {N.tokens} <span className="tag">measured</span></>}</td>
              <td><b>{R.verdicts[m.verdict]}</b><br /><span className="muted">{m.reason}</span></td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
    </section>
  )
}
