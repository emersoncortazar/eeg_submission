import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Outlet, Route, Routes } from 'react-router-dom'
import { DeskGate, Layout, useStatus, RentGate, ViewGate } from './components/Layout'
import { About } from './pages/About'
import { Board } from './pages/Board'
import { Desk } from './pages/Desk'
import { Home } from './pages/Home'
import { Jobs } from './pages/Jobs'
import { Join } from './pages/Join'
import { Lightning } from './pages/Lightning'
import { Match } from './pages/Match'
import { MyDeals } from './pages/MyDeals'
import { Plan } from './pages/Plan'
import { Prices } from './pages/Prices'
import { Rent } from './pages/Rent'
import { Screen } from './pages/Screen'
import './styles.css'

/** Passes the connected status on to the screens behind the passcode. */
function Gated() {
  const st = useStatus()
  return <DeskGate><Outlet context={st} /></DeskGate>
}

function Open() {
  const st = useStatus()
  return <ViewGate><Outlet context={st} /></ViewGate>
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/screen" element={<Screen />} />
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="/p/:token" element={<Match />} />
          <Route path="/p/:token/deals" element={<MyDeals />} />
          <Route element={<Gated />}>
            <Route path="/desk" element={<Desk />} />
          </Route>
          <Route element={<Open />}>
            <Route path="/board" element={<Board />} />
            <Route path="/jobs" element={<Jobs />} />
            <Route path="/plan" element={<Plan />} />
          </Route>
          <Route path="/lightning" element={<Lightning />} />
          <Route path="/prices" element={<Prices />} />
          <Route path="/rent" element={<RentGate><Rent /></RentGate>} />
          <Route path="/about" element={<About />} />
          <Route path="/join" element={<Join />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
)
