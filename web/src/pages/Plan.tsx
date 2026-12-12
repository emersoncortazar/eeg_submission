import { plan, priceToWin } from '../api'
import { PlanChart } from '../components/PlanChart'
import { longDate, money, shortDate } from '../format'
import { useLoad } from '../useLoad'
import { W } from '../words'

export function Plan() {
  const { data, error } = useLoad(() => plan(12), [], 15000)
  const ptw = useLoad(priceToWin, [])
  return (
    <>
      <h1>{W.plan.title}</h1>
      <p className="muted">{W.plan.hint}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <p className="muted">{W.loading}</p>}
      {data && (
        <div className="plan">
          <div className="charts">
            {data.chips.map(c => (
              <section key={c.chip} className="card">
                <h2>{c.chip}</h2>
                <p className={c.sell_out_week ? 'flag' : 'muted'}>
                  {c.sell_out_week ? `${W.plan.sellsOut} ${longDate(c.sell_out_week)}` : W.plan.noSellOut}
                </p>
                <PlanChart chip={c} />
                <details>
                  <summary>{W.plan.table}</summary>
                  <table>
                    <thead><tr><th>Week of</th><th className="n">Expected free</th><th className="n">Likely range</th><th className="n">Arriving</th></tr></thead>
                    <tbody>{c.weeks.map(w => (
                      <tr key={w.week}><td>{shortDate(w.week)}</td><td className="n">{w.expected_free}</td>
                        <td className="n">{w.low} to {w.high}</td><td className="n">{w.arrivals || ''}</td></tr>
                    ))}</tbody>
                  </table>
                </details>
              </section>
            ))}
          </div>
          <div className="side">
            <section className="card">
              <h2>{W.plan.push}</h2>
              <ul>{data.push.map(p => <li key={p.chip}><b>{p.chip}.</b> {p.why}</li>)}</ul>
            </section>
            <section className="card">
              <h2>{W.plan.stop}</h2>
              <ul>{data.stop_promising.map(p => <li key={p.chip}><b>{p.chip}.</b> {p.why}</li>)}</ul>
            </section>
            <section className="card">
              <h2>{W.plan.byPartner}</h2>
              <table>
                <thead><tr><th>Partner</th><th className="n">Open GPUs</th><th className="n">Expected</th></tr></thead>
                <tbody>{data.by_partner.map(p => (
                  <tr key={p.partner}><td>{p.partner}</td><td className="n">{p.open_gpus}</td><td className="n">{p.expected_gpus}</td></tr>
                ))}</tbody>
              </table>
            </section>
            {ptw.data && (
              <section className="card">
                <h2>{W.plan.priceToWin}</h2>
                <p className="muted">{W.plan.priceToWinHint}</p>
                <table>
                  <thead><tr><th>GPU</th><th className="n">Now</th><th className="n">To win</th></tr></thead>
                  <tbody>{ptw.data.chips.map(c => (
                    <tr key={c.chip}><td>{c.chip}</td><td className="n">{money(c.current_price, true)}</td>
                      <td className="n">{money(c.price_to_win, true)}</td></tr>
                  ))}</tbody>
                </table>
              </section>
            )}
          </div>
        </div>
      )}
    </>
  )
}
