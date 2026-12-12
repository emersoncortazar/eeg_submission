import { useEffect, useState } from 'react'
import { capacity } from '../api'
import { MachinesNow } from '../components/MachinesNow'
import { ago, chipName, when } from '../format'
import type { CapacityCell } from '../types'
import { useLoad } from '../useLoad'
import { W } from '../words'

const B = W.board
/** One word for a one-GPU machine; the number free for anything larger. Colour is never the only signal. */
function cell(c: CapacityCell, trainOnly: boolean): [string, string] {
  if (c.down >= c.owned) return ['off', B.off]
  if ((c.task ?? 0) > 0) return ['busy', B.training]
  if (trainOnly) return [c.free > 0 ? 'free' : 'taken', c.free > 0 ? B.trainOnly : B.taken]
  if (c.owned > 1) return [c.free > 0 ? 'free' : 'taken', String(c.free)]
  if (c.free > 0) return ['free', B.free]
  return c.held > 0 ? ['held', B.held] : ['taken', B.taken]
}

export function Board() {
  const { data, error, at } = useLoad(() => capacity(12), [], 3000)
  const [now, setNow] = useState(Date.now())
  const [picked, setPicked] = useState<{ site: string; chip: string; c: CapacityCell } | null>(null)
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t) }, [])
  const pm = data?.period_minutes ?? 10
  const periods = data?.rows[0]?.periods.map(p => p.period) ?? []
  return (
    <>
      <h1>{B.title}</h1>
      <p className="legend">
        <span className="muted">{B.hint}</span>
        {at && <span className="muted right" role="status">{B.updated} {ago(now - at)}</span>}
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <p className="muted">{W.loading}</p>}
      {data && data.rows.length === 0 && <p className="card empty">{W.empty.machines}</p>}
      {data && data.rows.length > 0 && (
        <div className="scroll"><table className="board">
          <thead><tr><th>Machine</th>{periods.map(p => <th key={p} className="n">{when(p, pm)}</th>)}</tr></thead>
          <tbody>{data.rows.map(r => (
            <tr key={r.machine_id ?? r.site + r.chip}>
              <td className="who"><b>{r.site}</b><span className="muted" title={r.chip}>{chipName(r.chip)}</span>
                {r.via === 'browser' && <span className="muted">{r.serves ? W.join.viaBrowserModel : W.join.viaBrowser}</span>}</td>
              {r.periods.map(c => {
                const [kind, text] = cell(c, r.serves === false)
                return (
                  <td key={c.period}>
                    <button className={'cell ' + kind} aria-label={`${r.site}, ${when(c.period, pm)}: ${text}`}
                      onClick={() => setPicked({ site: r.site, chip: r.chip, c })}>{text}</button>
                  </td>
                )
              })}
            </tr>
          ))}</tbody>
        </table></div>
      )}
      {picked && (
        <aside className="card detail" aria-live="polite">
          <h2>{picked.site}, from {when(picked.c.period, pm)}</h2>
          <p className="muted">{chipName(picked.chip)}</p>
          <dl>{Object.entries(B.parts).map(([k, label]) => (
            <div key={k}><dt>{label}</dt><dd>{picked.c[k as keyof CapacityCell]}</dd></div>
          ))}</dl>
          <button onClick={() => setPicked(null)}>{W.registerDialog.close}</button>
        </aside>
      )}
      <MachinesNow />
    </>
  )
}
