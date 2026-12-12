// Sacha owns this screen (tasks C19, C20). This is a read-only placeholder so the routes work.
import { useState } from 'react'
import { allDeals, partners } from '../api'
import { longDate } from '../format'
import { useLoad } from '../useLoad'
import { W } from '../words'

export function Desk() {
  const deals = useLoad(allDeals, [], 10000)
  const people = useLoad(partners, [])
  const [copied, setCopied] = useState<number | null>(null)
  const copy = (id: number, token: string) =>
    navigator.clipboard.writeText(`${location.origin}/p/${token}`).then(() => setCopied(id))
  return (
    <>
      <h1>{W.desk.title}</h1>
      <p className="muted">{W.desk.pending}</p>
      <h2>{W.desk.requests}</h2>
      {deals.error && <p className="error" role="alert">{deals.error}</p>}
      <div className="scroll"><table>
        <thead><tr><th>From</th><th>Customer</th><th>GPUs</th><th>Starts</th><th>Weeks</th><th>Status</th></tr></thead>
        <tbody>{deals.data?.deals.map(d => (
          <tr key={d.id}>
            <td>{d.partner ?? d.brought_by}</td><td>{d.end_customer}</td><td>{d.count} x {d.chip}</td>
            <td>{longDate(d.start)}</td><td className="n">{d.weeks}</td>
            <td><span className={'status ' + d.status}>{W.deals.status[d.status]}</span>{d.conflict && ' Conflict'}</td>
          </tr>
        ))}</tbody>
      </table></div>
      <h2>{W.desk.partners}</h2>
      {people.error && <p className="error" role="alert">{people.error}</p>}
      <div className="scroll"><table>
        <thead><tr><th>Partner</th><th>Kind</th><th>May sell (used of most)</th><th></th></tr></thead>
        <tbody>{people.data?.partners.map(p => (
          <tr key={p.id}>
            <td>{p.name}</td><td>{p.kind}</td>
            <td>{p.allocations.map(a => `${a.chip}: ${a.used} of ${a.max_gpus}`).join(', ')}</td>
            <td><button onClick={() => copy(p.id, p.token)}>{copied === p.id ? W.desk.copied : W.desk.copy}</button></td>
          </tr>
        ))}</tbody>
      </table></div>
    </>
  )
}
