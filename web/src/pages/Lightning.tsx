// The client view, for Lightning AI's own clients: say what you want to run, get a recommended GPU setup and its cost,
// see every live GPU and its state (the bars and labels from the old EEG Demo tab), and reserve one through the rent flow.
import { Link } from 'react-router-dom'
import { useAtDesk, useStatus } from '../components/Layout'
import { Recommend } from '../components/Recommend'
import { W } from '../words'
import '../hig.css'
import { Board } from './Board'
import { Prices } from './Prices'

const L = W.lightning

export function Lightning() {
  const st = useStatus(), atDesk = useAtDesk()
  const canReserve = !!st && (st.open_rent || atDesk)
  return (
    <div className="tabpage">
      <header><h1>{L.title}</h1><p className="lead">{L.lead}</p></header>
      {st?.recommend_ready ? <Recommend /> : <p role="status" className="card">{st ? L.unavailable : L.connecting}</p>}
      {st && (st.open_view || atDesk) && <section className="live-gpus hig">
        <Board whose="joined" />
        <div className="card reserve-bar">
          <p className="muted">{canReserve ? L.reserveWhat : L.reserveLocked}</p>
          <Link className="button primary" to="/rent">{L.reserve}</Link>
        </div>
      </section>}
      {st && (st.open_view || atDesk) && <div className="hig"><Board whose="operator" /></div>}
      <section><Prices inside /></section>
      <p className="muted">{L.note}</p>
    </div>
  )
}
