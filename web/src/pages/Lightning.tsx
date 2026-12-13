// The client view, for Lightning AI's own clients: say what you want to run, get a recommended GPU setup and its cost,
// and see every live GPU and its state.
import { useAtDesk, useStatus } from '../components/Layout'
import { Recommend } from '../components/Recommend'
import { W } from '../words'
import '../hig.css'
import { Board } from './Board'
import { Prices } from './Prices'

const L = W.lightning

export function Lightning() {
  const st = useStatus(), atDesk = useAtDesk()
  return (
    <div className="tabpage">
      <header><h1>{L.title}</h1><p className="lead">{L.lead}</p></header>
      {st?.recommend_ready ? <Recommend /> : <p role="status" className="card">{st ? L.unavailable : L.connecting}</p>}
      {st && (st.open_view || atDesk) && <section className="live-gpus hig">
        <Board whose="joined" />
      </section>}
      {st && (st.open_view || atDesk) && <div className="hig"><Board whose="operator" /></div>}
      <section><Prices inside /></section>
      <p className="muted">{L.note}</p>
    </div>
  )
}
