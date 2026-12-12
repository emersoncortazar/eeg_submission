import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Outlet, Route, Routes } from 'react-router-dom'
import { DeskGate, Layout, useStatus } from './components/Layout'
import { About } from './pages/About'
import { Board } from './pages/Board'
import { Desk } from './pages/Desk'
import { Join } from './pages/Join'
import { Match } from './pages/Match'
import { MyDeals } from './pages/MyDeals'
import { Plan } from './pages/Plan'
import './styles.css'

/** Passes the connected status on to the screens behind the passcode. */
function Gated() {
  const st = useStatus()
  return <DeskGate><Outlet context={st} /></DeskGate>
}

function Home() {
  return (
    <div className="card narrow">
      <h1>Vitals</h1>
      <p>Partners open the link the desk gave them. The team that owns the machines uses the desk, the board and the plan.</p>
      <p><Link to="/desk">Open the desk</Link></p>
    </div>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="/p/:token" element={<Match />} />
          <Route path="/p/:token/deals" element={<MyDeals />} />
          <Route element={<Gated />}>
            <Route path="/desk" element={<Desk />} />
            <Route path="/board" element={<Board />} />
            <Route path="/plan" element={<Plan />} />
          </Route>
          <Route path="/about" element={<About />} />
          <Route path="/join" element={<Join />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
)
