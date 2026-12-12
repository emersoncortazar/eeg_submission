import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Route, Routes } from 'react-router-dom'
import { DeskGate, Layout } from './components/Layout'
import { About } from './pages/About'
import { Board } from './pages/Board'
import { Desk } from './pages/Desk'
import { Match } from './pages/Match'
import { MyDeals } from './pages/MyDeals'
import { Plan } from './pages/Plan'
import './styles.css'

function Home() {
  return (
    <div className="card narrow">
      <h1>Vitals</h1>
      <p>Partners open their own link. Lightning's team uses the desk, the board and the plan.</p>
      <p><Link to="/p/sample-token-c">Open as Partner C (sample)</Link></p>
      <p><Link to="/board">Open the Lightning side</Link></p>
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
          <Route path="/desk" element={<DeskGate><Desk /></DeskGate>} />
          <Route path="/board" element={<DeskGate><Board /></DeskGate>} />
          <Route path="/plan" element={<DeskGate><Plan /></DeskGate>} />
          <Route path="/about" element={<About />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
)
