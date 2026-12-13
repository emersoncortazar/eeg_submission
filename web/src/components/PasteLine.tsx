// The one line to paste in a GPU server's terminal, with a copy button.
import { useState } from 'react'
import { serverAddress } from '../api'
import { joinCommand } from '../join'
import { W } from '../words'

const P = W.paste

function Line({ windows, code }: { windows: boolean; code: string }) {
  const [copied, setCopied] = useState(false)
  const line = joinCommand(serverAddress(), code, W.join.yourName, windows)
  return (
    <div className="paste">
      <h3>{windows ? P.windows : P.mac}</h3>
      <p className="muted">{windows ? P.openWindows : P.openMac}</p>
      <div className="row">
        <pre className="command">{line}</pre>
        <button className="primary" aria-label={`${P.copy}, ${windows ? P.windows : P.mac}`}
          onClick={() => navigator.clipboard.writeText(line).then(() => setCopied(true), () => {})}>{copied ? W.desk.copied : P.copy}</button>
      </div>
    </div>
  )
}

export function PasteLine({ code = '' }: { code?: string }) {
  return (
    <section className="card">
      <h2>{P.title}</h2>
      <p>{P.what}</p>
      <Line windows={false} code={code} />
      <ul className="muted">{P.agree.map(s => <li key={s}>{s}</li>)}</ul>
    </section>
  )
}
