import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { myDeals } from '../api'
import { useStatus } from '../components/Layout'
import { length, timeLeft, whenLong } from '../format'
import { useLoad } from '../useLoad'
import { W } from '../words'
import { useCellLabels } from '../hig'

export function MyDeals() {
  const { token = '' } = useParams()
  const pm = useStatus()?.period_minutes ?? 10
  const { data, error } = useLoad(() => myDeals(token), [token], 5000)
  const [now, setNow] = useState(Date.now())
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t) }, [])
  useCellLabels()
  return (
    <div className="hig">
      <h1>{W.deals.title}</h1>
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <p className="muted">{W.loading}</p>}
      {data && data.deals.length === 0 && <p className="card empty">{W.empty.deals}</p>}
      {data && data.deals.length > 0 && (
        <div className="scroll"><table>
          <thead><tr><th>Customer</th><th>On</th><th>Starts</th><th>Length</th><th>Status</th><th>Hold</th></tr></thead>
          <tbody>{data.deals.map(d => {
            const left = d.hold_expires_at ? timeLeft(d.hold_expires_at, now) : null
            return (
              <tr key={d.id}>
                <td>{d.end_customer}{d.conflict && <><br /><span className="flag">{W.deals.conflict}</span></>}</td>
                <td>{d.count} x {d.chip_name}</td>
                <td>{whenLong(d.start, pm)}</td>
                <td>{length(d.periods, pm)}</td>
                <td><span className={'status ' + d.status}>{W.deals.status[d.status] ?? d.status}</span></td>
                <td>{left && `${left} ${W.deals.holdLeft}`}</td>
              </tr>
            )
          })}</tbody>
        </table></div>
      )}
    </div>
  )
}
