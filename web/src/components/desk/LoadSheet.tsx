// C29: load the operator's own spreadsheet, with every bad row shown in plain words.
import { useState } from 'react'
import type { FormEvent } from 'react'
import { ImportError, importSheet, templateUrl } from '../../api'
import type { ImportRowError } from '../../api'
import { W } from '../../words'

const S = W.desk.sheet

export function LoadSheet({ done }: { done: () => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [loaded, setLoaded] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [rows, setRows] = useState<ImportRowError[]>([])

  async function send(e: FormEvent) {
    e.preventDefault()
    if (!file) return
    setBusy(true); setLoaded(null); setError(null); setRows([])
    try {
      const { loaded: n } = await importSheet(file)
      setLoaded(`${S.loaded} ${n.machines} ${S.machines}, ${n.commitments} ${S.commitments}, ${n.deals} ${S.deals}, ${n.partners} ${S.partners}.`)
      done()
    } catch (err) {
      setError(err instanceof Error ? err.message : W.errors.generic)
      if (err instanceof ImportError) setRows(err.errors)
    } finally { setBusy(false) }
  }

  return (
    <form className="card" onSubmit={send}>
      <h2>{S.title}</h2>
      <p className="muted">{S.what} <a href={templateUrl()} download>{S.template}</a></p>
      <div className="row">
        <input type="file" accept=".xlsx" aria-label={S.title} style={{ width: 'auto' }}
          onChange={e => setFile(e.target.files?.[0] ?? null)} />
        <button className="primary" disabled={!file || busy}>{S.go}</button>
        {loaded && <span role="status">{loaded}</span>}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {rows.length > 1 && <ul>{rows.map((r, i) => <li key={i}>{r.message}</li>)}</ul>}
    </form>
  )
}
