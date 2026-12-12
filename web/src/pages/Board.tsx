import { useEffect, useState } from 'react'
import { capacity } from '../api'
import { ago, shortDate, thisMonday } from '../format'
import type { CapacityWeek } from '../types'
import { useLoad } from '../useLoad'
import { W } from '../words'

const level = (free: number) => (free <= 0 ? 'none' : free < 32 ? 'low' : 'plenty')

export function Board() {
  const { data, error, at } = useLoad(() => capacity(thisMonday(), 12), [], 5000)
  const [now, setNow] = useState(Date.now())
  const [picked, setPicked] = useState<{ site: string; chip: string; w: CapacityWeek } | null>(null)
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t) }, [])
  const weeks = data?.rows[0]?.weeks.map(w => w.week) ?? []
  return (
    <>
      <h1>{W.board.title}</h1>
      <p className="muted">{W.board.hint}</p>
      <p className="legend">
        <span className="cell none">0</span> {W.board.none}
        <span className="cell low">8</span> {W.board.low}
        <span className="cell plenty">64</span> {W.board.plenty}
        {at && <span className="muted right" role="status">{W.board.updated} {ago(now - at)}</span>}
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <p className="muted">{W.loading}</p>}
      {data && (
        <div className="scroll"><table className="board">
          <thead><tr><th>Site</th><th>GPU</th>{weeks.map(w => <th key={w} className="n">{shortDate(w)}</th>)}</tr></thead>
          <tbody>{data.rows.map(r => (
            <tr key={r.site + r.chip}>
              <td>{r.site}</td><td>{r.chip}</td>
              {r.weeks.map(w => (
                <td key={w.week} className="n">
                  <button className={'cell ' + level(w.free)}
                    aria-label={`${r.site}, ${r.chip}, week of ${shortDate(w.week)}: ${w.free} free`}
                    onClick={() => setPicked({ site: r.site, chip: r.chip, w })}>{w.free}</button>
                </td>
              ))}
            </tr>
          ))}</tbody>
        </table></div>
      )}
      {picked && (
        <aside className="card detail" aria-live="polite">
          <h2>{picked.chip} at {picked.site}, week of {shortDate(picked.w.week)}</h2>
          <dl>{Object.entries(W.board.parts).map(([k, label]) => (
            <div key={k}><dt>{label}</dt><dd>{picked.w[k as keyof CapacityWeek]} GPUs</dd></div>
          ))}</dl>
          <button onClick={() => setPicked(null)}>{W.registerDialog.close}</button>
        </aside>
      )}
    </>
  )
}
