import { useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { NavLink, Outlet, useLocation, useParams } from 'react-router-dom'
import { USE_FAKE, getPasscode, setPasscode } from '../api'
import { W } from '../words'

export function Layout() {
  const { token } = useParams()
  const { pathname } = useLocation()
  const partnerSide = pathname.startsWith('/p/')
  const links = partnerSide
    ? [[`/p/${token}`, W.nav.match], [`/p/${token}/deals`, W.nav.deals]]
    : [['/desk', W.nav.desk], ['/board', W.nav.board], ['/plan', W.nav.plan], ['/about', W.nav.about]]
  return (
    <>
      <header className="top">
        <span className="brand">{W.product}</span>
        <nav aria-label="Screens">
          {links.map(([to, label]) => <NavLink key={to} to={to} end>{label}</NavLink>)}
        </nav>
      </header>
      {pathname !== '/about' && <p className="banner">{W.sample}</p>}
      {USE_FAKE && <p className="banner quiet">{W.fake}</p>}
      <main><Outlet /></main>
    </>
  )
}

/** The Lightning side asks for the passcode once per browser tab. Skipped on fake data. */
export function DeskGate({ children }: { children: ReactNode }) {
  const [ok, setOk] = useState(USE_FAKE || getPasscode() !== '')
  const [value, setValue] = useState('')
  if (ok) return <>{children}</>
  const submit = (e: FormEvent) => { e.preventDefault(); if (value) { setPasscode(value); setOk(true) } }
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
