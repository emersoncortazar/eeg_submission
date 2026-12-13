// The site's footer: add a laptop or a GPU server with one line, or join from this browser, and where numbers come from.
// Moved here from the EEG Demo page so the client and sales desk screens keep the GPUs on top.
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { joinLink } from '../join'
import type { Status } from '../types'
import { W } from '../words'
import { PasteLine } from './PasteLine'
import '../hig.css'

const H = W.home, F = W.footer

function BrowserJoin({ code, setCode, needsCode }: { code: string; setCode: (c: string) => void; needsCode: boolean }) {
  const go = useNavigate()
  const [name, setName] = useState('')
  const submit = (e: FormEvent) => {
    e.preventDefault()
    go(`${joinLink('', code.trim())}${code.trim() ? '&' : '?'}name=${encodeURIComponent(name.trim())}`, { state: { accepted: true } })
  }
  return (
    <form className="card" onSubmit={submit}>
      <h2>{H.joinTitle}</h2>
      <p className="muted">{H.joinWhat}</p>
      {needsCode && <label>{H.code}<input required value={code} onChange={e => setCode(e.target.value)} autoCapitalize="off" autoCorrect="off" spellCheck={false} /></label>}
      <label>{W.join.whose}<input required value={name} onChange={e => setName(e.target.value)} placeholder={W.join.example} /></label>
      <button className="primary big-button">{H.go}</button>
      {needsCode && <p className="muted">{H.codeHint}</p>}
    </form>
  )
}

export function AddFooter({ status }: { status: Status | null }) {
  const [params] = useSearchParams()
  const [code, setCode] = useState(params.get('code') ?? '')
  const [open, setOpen] = useState(() => window.location.hash === '#add')
  useEffect(() => {
    const look = () => { if (window.location.hash === '#add') { setOpen(true); document.getElementById('add')?.scrollIntoView() } }
    look()
    window.addEventListener('hashchange', look)
    return () => window.removeEventListener('hashchange', look)
  }, [])
  return (
    <footer className="site-foot hig">
      <details id="add" className="card add-foot" open={open} onToggle={e => setOpen((e.target as HTMLDetailsElement).open)}>
        <summary><b>{F.title}</b><span className="muted">{F.lead}</span></summary>
        <div className="two">
          <PasteLine code={code.trim()} />
          <BrowserJoin code={code} setCode={setCode} needsCode={status?.join_code_needed !== false} />
        </div>
        <details className="card"><summary>{H.safeTitle}</summary><ul>{H.safe.map(x => <li key={x}>{x}</li>)}</ul></details>
      </details>
      <nav className="foot-links"><Link to="/about">{F.about}</Link></nav>
    </footer>
  )
}
