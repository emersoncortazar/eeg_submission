// The EEG Demo tab (client view): every GPU, its state and what is free. Adding one is in the site footer (AddFooter).
import { DeskGate, useAtDesk, useStatus } from '../components/Layout'
import { W } from '../words'
import '../hig.css'
import { Board } from './Board'

const H = W.home

export function Home() {
  const st = useStatus(), atDesk = useAtDesk()
  return (
    <div className="tabpage hig">
      <header><h1>{H.title}</h1><p className="lead">{H.lead}</p></header>
      {st && (st.open_view || atDesk ? <Board whose="joined" /> : <DeskGate><Board whose="joined" /></DeskGate>)}
    </div>
  )
}
