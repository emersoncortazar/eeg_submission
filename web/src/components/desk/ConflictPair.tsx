// Two deals for the same customer, side by side, so the desk can decide which one stands.
import type { Deal } from '../../types'
import { length, whenLong } from '../../format'
import { W } from '../../words'

const P = W.desk.pair

export function ConflictPair({ deals, periodMinutes, act, close }: {
  deals: Deal[]; periodMinutes: number
  act: (id: number, a: 'approve' | 'decline') => void; close: () => void
}) {
  return (
    <section className="card" aria-label={P.title}>
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <h2 style={{ margin: 0 }}>{P.title}: {deals[0]?.end_customer}</h2>
        <button onClick={close}>{P.close}</button>
      </div>
      <div className="grid">
        {deals.map(d => (
          <div key={d.id}>
            <h3>#{d.id}</h3>
            <p><strong>{P.from}:</strong> {d.partner ?? d.seller_name}</p>
            <p><strong>{P.when}:</strong> {new Date(d.created_at).toLocaleString('en-US')}</p>
            <p><strong>{P.on}:</strong> {d.count} x {d.chip_name}, {whenLong(d.start, periodMinutes)}, {length(d.periods, periodMinutes)}</p>
            <p><strong>{P.status}:</strong> {W.deals.status[d.status]}</p>
            <span className="row">
              {d.status === 'requested' && <button className="primary" onClick={() => act(d.id, 'approve')}>{W.desk.approve}</button>}
              {(d.status === 'requested' || d.status === 'approved') && <button onClick={() => act(d.id, 'decline')}>{W.desk.decline}</button>}
            </span>
          </div>
        ))}
      </div>
    </section>
  )
}
