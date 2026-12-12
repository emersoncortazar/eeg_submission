import { plan } from '../api'
import { useStatus } from '../components/Layout'
import { PlanChart } from '../components/PlanChart'
import { when, whenLong } from '../format'
import { useLoad } from '../useLoad'
import { W } from '../words'
import '../hig.css'

const P = W.plan

export function Plan() {
  const pm = useStatus()?.period_minutes ?? 10
  const { data, error } = useLoad(() => plan(12), [], 5000)
  return (
    <div className="hig">
      <h1>{P.title}</h1>
      <p className="muted">{P.hint}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <p className="muted">{W.loading}</p>}
      {data && data.chips.length === 0 && <p className="card empty">{W.empty.machines}</p>}
      {data && data.chips.length > 0 && data.by_partner.length === 0 && <p className="card empty">{W.empty.plan}</p>}
      {data && data.chips.length > 0 && data.by_partner.length > 0 && (
        <div className="plan">
          <div className="charts">
            {data.chips.map(c => (
              <section key={c.chip} className="card">
                <h2>{c.chip}</h2>
                <p className={c.sell_out_week ? 'flag' : 'muted'}>
                  {c.sell_out_week ? `${P.fullFrom} ${whenLong(c.sell_out_week, pm)}` : P.notFull}
                </p>
                <PlanChart chip={c} pm={pm} />
                <details>
                  <summary>{P.table}</summary>
                  <table>
                    <thead><tr><th>From</th><th className="n">Expected free</th><th className="n">Likely range</th></tr></thead>
                    <tbody>{c.periods.map(w => (
                      <tr key={w.period}><td>{when(w.period, pm)}</td><td className="n">{w.expected_free}</td>
                        <td className="n">{w.low} to {w.high}</td></tr>
                    ))}</tbody>
                  </table>
                </details>
              </section>
            ))}
          </div>
          <div className="side">
            {data.push.length > 0 && (
              <section className="card">
                <h2>{P.push}</h2>
                <ul>{data.push.map(p => <li key={p.chip}><b>{p.chip}.</b> {p.why}</li>)}</ul>
              </section>
            )}
            {data.stop_promising.length > 0 && (
              <section className="card">
                <h2>{P.stop}</h2>
                <ul>{data.stop_promising.map(p => <li key={p.chip}><b>{p.chip}.</b> {p.why}</li>)}</ul>
              </section>
            )}
            <section className="card">
              <h2>{P.byPartner}</h2>
              <table>
                <thead><tr><th>Who</th><th className="n">Open GPUs</th><th className="n">Expected</th></tr></thead>
                <tbody>{data.by_partner.map(p => (
                  <tr key={p.partner}><td>{p.partner}</td><td className="n">{p.open_gpus}</td><td className="n">{p.expected_gpus}</td></tr>
                ))}</tbody>
              </table>
            </section>
          </div>
        </div>
      )}
    </div>
  )
}
