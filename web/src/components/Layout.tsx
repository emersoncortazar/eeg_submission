import { useEffect, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { Link, NavLink, Outlet, useLocation, useOutletContext, useParams } from 'react-router-dom'
import { USE_STUBS, getPasscode, setPasscode, status } from '../api'
import { longDate } from '../format'
import type { Status } from '../types'
import { useLoad } from '../useLoad'
import { W } from '../words'

/** What is connected, shared with every screen. Null until the server has answered. */
export const useStatus = () => useOutletContext<Status | null>()

export function Layout() {
  const { token } = useParams()
  const { pathname } = useLocation()
  const { data, error } = useLoad(status, [], 5000)
  const partnerSide = pathname.startsWith('/p/')
  const teamPage = ['/desk', '/jobs', '/plan', '/about', '/board'].includes(pathname)
  const links = pathname === '/join' ? []      // someone joining a laptop is shown nothing else
    : partnerSide
    ? [[`/p/${token}`, W.nav.match], [`/p/${token}/deals`, W.nav.deals]]
    : [['/', W.nav.demo], ['/lightning', W.nav.lightning]]
  const team = [['/desk', W.nav.desk], ['/jobs', W.nav.jobs], ['/plan', W.nav.plan], ['/about', W.nav.about]]
  const n = data?.machines_connected ?? 0
  // A partner is never shown the size of the fleet, only whether anything is connected.
  const machinesLine = n === 0 ? W.connected.none
    : partnerSide || pathname === '/join' ? W.connected.some : `${n} ${n === 1 ? 'machine' : 'machines'} connected`
  return (
    <>
      <header className="top">
        <span className="brand">{W.product}</span>
        <nav aria-label="Screens">
          {links.map(([to, label]) => <NavLink key={to} to={to} end>{label}</NavLink>)}
        </nav>
      </header>
      {USE_STUBS && <p className="banner loud">{W.stubs}</p>}
      <p className="banner quiet" role="status">
        {!data ? (error ? W.connected.unreachable : ' ') : (
          <>{machinesLine}{data.price_list_read && ` · ${W.connected.priceList} ${longDate(data.price_list_read)}`}</>
        )}
      </p>
      {teamPage && <nav className="teamnav" aria-label={W.nav.team}>{team.map(([to, label]) => <NavLink key={to} to={to} end>{label}</NavLink>)}</nav>}
      <main><Outlet context={data} /></main>
      {!partnerSide && !teamPage && pathname !== '/join' && <footer className="foot"><Link to="/about">{W.home.about}</Link> <Link to="/desk">{W.home.team}</Link></footer>}
    </>
  )
}

/** True when this person may change things: the server has no passcode, or they have typed it in this tab. */
export function useAtDesk(): boolean {
  const st = useStatus()
  return USE_STUBS || getPasscode() !== '' || (st !== null && !st.desk_locked)
}

/** Screens that only show things. Open to anyone when the server says so; otherwise the same passcode as the desk. */
export function ViewGate({ children }: { children: ReactNode }) {
  const st = useStatus()
  return st?.open_view ? <>{children}</> : <DeskGate>{children}</DeskGate>
}

/** Renting: open to anyone when the server says so; otherwise the desk's passcode. */
export function RentGate({ children }: { children: ReactNode }) {
  const st = useStatus()
  return st?.open_rent ? <>{children}</> : <DeskGate>{children}</DeskGate>
}

/** The operator's side asks for the passcode once per browser tab, when the server has one set. */
export function DeskGate({ children }: { children: ReactNode }) {
  const st = useStatus()
  const [have, setHave] = useState(getPasscode() !== '')
  const [value, setValue] = useState('')
  useEffect(() => {
    const lock = () => setHave(false)
    window.addEventListener('vitals-locked', lock)
    return () => window.removeEventListener('vitals-locked', lock)
  }, [])
  if (USE_STUBS || have || (st && !st.desk_locked)) return <>{children}</>
  if (!st) return null
  const submit = (e: FormEvent) => { e.preventDefault(); if (value) { setPasscode(value); setHave(true) } }
  return (
    <form className="card narrow" onSubmit={submit}>
      <p>{W.desk.passcodeHint}</p>
      <label>{W.desk.passcode}
        <input type="password" value={value} onChange={e => setValue(e.target.value)} autoFocus />
      </label>
      <button className="primary">{W.desk.enter}</button>
    </form>
  )
}
