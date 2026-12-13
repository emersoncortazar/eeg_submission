import { useEffect, useState, useSyncExternalStore } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { Link, NavLink, Outlet, useLocation, useOutletContext, useParams } from 'react-router-dom'
import { ApiError, USE_STUBS, getPasscode, setPasscode, status, verifyDesk } from '../api'
import { deskAccess } from '../desk'
import { longDate } from '../format'
import type { Status } from '../types'
import { useLoad } from '../useLoad'
import { W } from '../words'

/** What is connected, shared with every screen. Null until the server has answered. */
export const useStatus = () => useOutletContext<Status | null>()

function subscribeAccess(listener: () => void) {
  window.addEventListener('vitals-access', listener)
  return () => window.removeEventListener('vitals-access', listener)
}
const useSignedIn = () => useSyncExternalStore(subscribeAccess, () => !!getPasscode())

export function Layout() {
  const { token } = useParams()
  const { pathname } = useLocation()
  const [retry, setRetry] = useState(0)
  const { data, error } = useLoad(status, [retry], 5000)
  const access = deskAccess(data, useSignedIn())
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
        {!data ? (error ? <>{W.connected.unreachable} <button onClick={() => setRetry(i => i + 1)}>{W.rent.retry}</button></> : W.desk.connecting) : (
          <>{machinesLine}{data.price_list_read && ` · ${W.connected.priceList} ${longDate(data.price_list_read)}`}</>
        )}
      </p>
      {teamPage && <nav className="teamnav" aria-label={W.nav.team}>
        {team.map(([to, label]) => <NavLink key={to} to={to} end>{label}</NavLink>)}
        {access === 'signedIn' && <button type="button" onClick={() => setPasscode('')}>{W.desk.signOut}</button>}
      </nav>}
      <main><Outlet context={data} /></main>
      {!partnerSide && !teamPage && pathname !== '/join' && <footer className="foot">
        <Link to="/about">{W.home.about}</Link>
        <Link to="/desk">{access === 'locked' ? W.home.team : W.home.desk}</Link>
      </footer>}
    </>
  )
}

/** True when this person may change things: the server has no passcode, or they have typed it in this tab. */
export function useAtDesk(): boolean {
  const st = useStatus()
  const access = deskAccess(st, useSignedIn())
  return USE_STUBS || access === 'signedIn' || access === 'open'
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
  const access = deskAccess(st, useSignedIn())
  const [value, setValue] = useState('')
  const [problem, setProblem] = useState('')
  const [checking, setChecking] = useState(false)
  const D = W.desk
  useEffect(() => {
    const lock = () => setProblem(D.expired)
    window.addEventListener('vitals-locked', lock)
    return () => window.removeEventListener('vitals-locked', lock)
  }, [D])
  if (USE_STUBS || access === 'signedIn' || access === 'open') return <>{children}</>
  if (access === 'pending') return null
  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!value || checking) return
    setChecking(true)
    setProblem('')
    try {
      if (!await verifyDesk(value)) { setProblem(D.cannotCheck); return }
      setPasscode(value)
      setValue('')
    } catch (err) {
      const rejected = err instanceof ApiError && err.code === 'bad_passcode'
      setProblem(rejected ? D.rejected : D.cannotCheck)
      if (rejected) setValue('')
    } finally { setChecking(false) }
  }
  return (
    <form className="card narrow" onSubmit={submit}>
      <h2>{W.home.team}</h2>
      <p>{D.passcodeHint}</p>
      <label>{D.passcode}
        <input type="password" autoComplete="current-password" required disabled={checking}
          value={value} onChange={e => { setValue(e.target.value); setProblem('') }} autoFocus />
      </label>
      {problem && <p className="error" role="alert">{problem}</p>}
      <button className="primary" disabled={!value || checking}>{checking ? D.checking : D.enter}</button>
    </form>
  )
}
