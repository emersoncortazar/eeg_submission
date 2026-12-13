import { W } from '../words'

export function About() {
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
    <>
      <h1>Where every number comes from</h1>
      <p className="muted">Nothing here is made up. Every value is one of these four kinds.</p>
      <div className="scroll"><table>
        <thead><tr><th>Kind</th><th>What you see</th><th>Where it comes from</th></tr></thead>
        <tbody>{rows.map(([t, a, b]) => <tr key={a}><td><span className="tag">{t}</span></td><td>{a}</td><td>{b}</td></tr>)}</tbody>
      </table></div>
      <p className="muted">{W.sources.speed}</p>
    </>
  )
}
