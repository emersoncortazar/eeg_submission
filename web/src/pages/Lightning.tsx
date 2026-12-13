// The Lightning AI viewer tab: what a GPU cloud's partner team would use. Their GPU types, prices and specs, and their own fleet.
import { useAtDesk, useStatus } from '../components/Layout'
import { Recommend } from '../components/Recommend'
import { LoadSheet } from '../components/desk/LoadSheet'
import { W } from '../words'
import { Board } from './Board'
import { Prices } from './Prices'

const L = W.lightning

export function Lightning() {
  const st = useStatus(), atDesk = useAtDesk()
  return (
    <div className="tabpage">
      <header><h1>{L.title}</h1><p className="lead">{L.lead}</p></header>
      {st?.recommend_ready ? <Recommend /> : <p role="status" className="card">{st ? L.unavailable : L.connecting}</p>}
      <section><Prices inside /></section>
      {st && (st.open_view || atDesk) && <Board whose="operator" />}
      {atDesk && <details className="card"><summary>{L.load}</summary><LoadSheet done={() => {}} /></details>}
      <p className="muted">{L.note}</p>
    </div>
  )
}
