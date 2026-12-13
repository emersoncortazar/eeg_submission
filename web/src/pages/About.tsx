import { useCellLabels } from '../hig'
import { W } from '../words'
import './pages.css'

const A = W.about
const KINDS = ['measured', 'published', 'calculated', 'entered'] as const

export function About() {
  useCellLabels()
  const rows: [string, string, string][] = [
    ['measured', 'Each machine, its chip and its memory', 'Found on the machine by the agent running on it.'],
    ['measured', 'Whether a machine is connected', 'A heartbeat every 5 seconds. Twenty seconds of silence and it is off the board.'],
    ['entered', W.sources.laptopRate, W.sources.laptopSource],
    ['calculated', W.sources.laptopCost, W.sources.laptopTime],
    ['measured', W.sources.laptopSpeed, W.rent.how],
    ['published', W.sources.published, W.sources.catalog],
    ['calculated', W.sources.costs, W.sources.hours],
    ['calculated', 'Memory a model and its users need', 'A formula, shown under "Show the math".'],
    ['calculated', 'What will be free in the coming periods', "From the registered deals and each one's chance of closing."],
    ['entered', 'Partners, what they may sell, and deals', 'Typed in by the people using the tool.'],
  ]
  return (
    <div className="hig page">
      <header className="page-head"><h1>{A.title}</h1><p className="lead">{A.lead}</p></header>
      <div className="kind-cards">
        {KINDS.map(k => (
          <div key={k} className="card">
            <span className="tag">{k}</span>
            <p>{A.kinds[k]}</p>
            <span className="muted small">{rows.filter(r => r[0] === k).length} {A.rows}</span>
          </div>
        ))}
      </div>
      <section>
        <h2>{A.tableTitle}</h2>
        <div className="scroll"><table>
          <thead><tr><th>{A.kind}</th><th>{A.what}</th><th>{A.from}</th></tr></thead>
          <tbody>{rows.map(([t, a, b]) => <tr key={a}><td><span className="tag">{t}</span></td><td><b>{a}</b></td><td>{b}</td></tr>)}</tbody>
        </table></div>
        <p className="muted">{W.sources.speed}</p>
      </section>
    </div>
  )
}
