import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { myDeals } from '../api'
import { longDate, timeLeft } from '../format'
import { useLoad } from '../useLoad'
import { W } from '../words'

export function MyDeals() {
  const { token = '' } = useParams()
  const { data, error } = useLoad(() => myDeals(token), [token], 15000)
  const [now, setNow] = useState(Date.now())
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 30000); return () => clearInterval(t) }, [])
  return (
    <>
      <h1>{W.deals.title}</h1>
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <p className="muted">{W.loading}</p>}
      {data && data.deals.length === 0 && <p className="muted">{W.deals.empty}</p>}
      {data && data.deals.length > 0 && (
        <div className="scroll"><table>
          <thead><tr><th>Customer</th><th>GPUs</th><th>Starts</th><th>Weeks</th><th>Status</th><th>Hold</th></tr></thead>
          <tbody>{data.deals.map(d => {
            const left = d.status === 'requested' && d.hold_expires_at ? timeLeft(d.hold_expires_at, now) : null
            return (
              <tr key={d.id}>
                <td>{d.end_customer}</td>
                <td>{d.count} x {d.chip}</td>
                <td>{longDate(d.start)}</td>
                <td className="n">{d.weeks}</td>
                <td><span className={'status ' + d.status}>{W.deals.status[d.status] ?? d.status}</span></td>
                <td>{left ? `${left} ${W.deals.holdLeft}` : d.status === 'requested' ? W.deals.holdOver : ''}</td>
              </tr>
            )
          })}</tbody>
        </table></div>
      )}
    </>
  )
}
