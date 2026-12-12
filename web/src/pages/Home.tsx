// The public front page. Anyone can see what this is, how many laptops are on the board, and join.
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useStatus } from '../components/Layout'
import { W } from '../words'

const H = W.home

export function Home() {
  const st = useStatus()
  const go = useNavigate()
  const [params] = useSearchParams()
  const [code, setCode] = useState(params.get('code') ?? '')
  const [name, setName] = useState('')
  const n = st?.machines_connected ?? null
  const submit = (e: FormEvent) => {
    e.preventDefault()
    go(`/join?code=${encodeURIComponent(code.trim())}&name=${encodeURIComponent(name.trim())}`, { state: { accepted: true } })
  }
  return (
    <div className="home">
      <section className="hero">
        <h1>{H.title}</h1>
        <p className="lead">{H.lead}</p>
        <p className="count" role="status">
          {n === null ? ' ' : <><b>{n}</b> {n === 1 ? H.oneOn : H.manyOn}</>}
        </p>
      </section>

      <form className="card" onSubmit={submit}>
        <h2>{H.joinTitle}</h2>
        <p className="muted">{H.joinWhat}</p>
        <div className="grid">
          <label>{H.code}
            <input required value={code} onChange={e => setCode(e.target.value)} autoCapitalize="off" autoCorrect="off" spellCheck={false} />
          </label>
          <label>{W.join.whose}
            <input required value={name} onChange={e => setName(e.target.value)} placeholder={W.join.example} />
          </label>
        </div>
        <button className="primary big-button">{H.go}</button>
        <p className="muted">{H.codeHint}</p>
      </form>

      <section className="card">
        <h2>{H.howTitle}</h2>
        <ol className="steps">{H.how.map(s => <li key={s}>{s}</li>)}</ol>
        <p className="muted">{H.honest}</p>
      </section>

      <section className="card">
        <h2>{H.safeTitle}</h2>
        <ul>{H.safe.map(s => <li key={s}>{s}</li>)}</ul>
        <p><Link to="/about">{H.about}</Link></p>
      </section>

      <p className="muted team"><Link to="/desk">{H.team}</Link></p>
    </div>
  )
}
