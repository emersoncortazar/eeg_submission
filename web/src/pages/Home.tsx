// The EEG Demo tab: the laptops in the room as a small data center. Rent one, watch them work, add yours.
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { DeskGate, useAtDesk, useStatus } from '../components/Layout'
import { PasteLine } from '../components/PasteLine'
import { joinLink } from '../join'
import { W } from '../words'
import '../hig.css'
import { Board } from './Board'
import { Rent } from './Rent'

const H = W.home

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

export function Home() {
  const st = useStatus(), atDesk = useAtDesk()
  const [params] = useSearchParams()
  useEffect(() => {
    if (window.location.hash === '#add') document.getElementById('add')?.scrollIntoView()
  }, [])
  const [code, setCode] = useState(params.get('code') ?? '')
  return (
    <div className="tabpage hig">
      <header><h1>{H.title}</h1><p className="lead">{H.lead}</p></header>
      {(st?.open_rent || atDesk) && <Rent inside />}
      {st && (st.open_view || atDesk ? <Board whose="joined" /> : <DeskGate><Board whose="joined" /></DeskGate>)}
      <div className="two" id="add"><PasteLine code={code.trim()} /><BrowserJoin code={code} setCode={setCode} needsCode={st?.join_code_needed !== false} /></div>
      <details className="card"><summary>{H.safeTitle}</summary><ul>{H.safe.map(s => <li key={s}>{s}</li>)}</ul></details>
    </div>
  )
}
