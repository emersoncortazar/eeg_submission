// The fleet, the way a data center team looks at it: how much is in use, by GPU type, and a map of every machine
// coloured by what it is doing. The same screen works for five laptops and for thousands of eight-GPU servers.
import { useEffect, useMemo, useState } from 'react'
import type { CSSProperties } from 'react'
import { capacity, machines } from '../api'
import { MachineCard, MachineTile } from '../components/MachinesNow'
import { ago, chipName } from '../format'
import type { Machine } from '../types'
import { useLoad } from '../useLoad'
import { W } from '../words'
import '../hig.css'

const B = W.board
type State = 'use' | 'held' | 'free' | 'off'
const STATES: State[] = ['use', 'held', 'free', 'off']
type Unit = { id: number; name: string; type: string; gpus: number; use: number; held: number; free: number; off: number; later: number; state: State; doing: string; m?: Machine }
const LEFT_AFTER_MS = 10 * 60000        // a laptop gone this long has left the fleet; it is not a broken server
const whole = (n: number) => n.toLocaleString('en-US')
const pct = (a: number, b: number) => (b ? Math.round(100 * a / b) : 0)

/** "Qualcomm(R) Adreno(TM) X1-85 GPU" reads as "Qualcomm Adreno X1-85 GPU". */
const typeName = (m: Machine | undefined, chip: string) =>
  ((m && m.via !== 'import' ? chipName(m.specs?.graphics ?? m.chip) : undefined) ?? chipName(chip) ?? W.now.unknown).replace(/\((R|TM)\)/g, '').replace(/ @.*$/, '').trim()

function Bar({ use, held, total, label }: { use: number; held: number; total: number; label: string }) {
  return (
    <div className="usebar" role="img" aria-label={label}>
      {use > 0 && <i className="use" style={{ flexGrow: use }} />}
      {held > 0 && <i className="held" style={{ flexGrow: held }} />}
      {total - use - held > 0 && <i className="rest" style={{ flexGrow: total - use - held }} />}
    </div>
  )
}

/** whose: the laptops that joined here, the operator's own fleet from their spreadsheet, or both on the old address. */
export function Board({ whose = 'all' }: { whose?: 'all' | 'joined' | 'operator' }) {
  const cap = useLoad(() => capacity(7), [], 5000)
  const fleet = useLoad(machines, [], 3000)
  const [now, setNow] = useState(Date.now())
  const [type, setType] = useState('')
  const [only, setOnly] = useState<State | ''>('')
  const [picked, setPicked] = useState<number | null>(null)
  const [tip, setTip] = useState<{ x: number; y: number; u: Unit } | null>(null)
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t) }, [])

  const { units, left } = useMemo(() => {
    const byId = new Map(fleet.data?.machines.map(m => [m.id, m]))
    const units: Unit[] = []
    let left = 0
    for (const r of cap.data?.rows ?? []) {
      const m = byId.get(r.machine_id ?? -1), c = r.periods[0], last = r.periods[r.periods.length - 1]
      if (!c || !c.owned) continue
      if (whose !== 'all' && (m?.via === 'import') !== (whose === 'operator')) continue
      if (c.down && m?.last_seen && m.via !== 'import' && Date.now() - new Date(m.last_seen).getTime() > LEFT_AFTER_MS) { left++; continue }
      const use = c.down ? 0 : c.sold + (c.task ?? 0), held = c.down ? 0 : c.held + c.buffer, off = c.down
      const free = Math.max(0, c.owned - use - held - off)
      const state: State = off ? 'off' : use ? 'use' : held ? 'held' : 'free'
      const doing = state === 'use' && m?.running && m.running !== 'idle' ? W.now.states[m.running] ?? B.states.use : B.states[state]
      units.push({ id: r.machine_id ?? 0, name: (m?.via === 'import' ? m.name : null) ?? r.site, type: typeName(m, r.chip), gpus: c.owned, use, held, free, off, later: last?.free ?? 0, state, doing, m })
    }
    return { units, left }
  }, [cap.data, fleet.data, whose])

  const pools = useMemo(() => {
    const out = new Map<string, Unit[]>()
    for (const u of units) out.set(u.type, [...(out.get(u.type) ?? []), u])
    return [...out].map(([name, us]) => ({ name, us, ...sum(us) })).sort((a, b) => b.gpus - a.gpus || a.name.localeCompare(b.name))
  }, [units])
  const all = sum(units), on = all.gpus - all.off
  const shown = pools.filter(p => !type || p.name === type).map(p => ({ ...p, us: p.us.filter(u => !only || (only === 'free' ? u.free > 0 : u.state === only)) }))
  const count = shown.reduce((n, p) => n + p.us.length, 0)
  const size = count <= 30 ? 'big' : count <= 300 ? 'mid' : 'tiny'
  const sel = units.find(u => u.id === picked)
  const error = cap.error ?? fleet.error

  if (whose === 'operator' && units.length === 0) return null       // no inventory is loaded, so there is nothing to show
  if (!cap.data || !fleet.data) return <><h2>{B.title}</h2>{error ? <p className="error" role="alert">{error}</p> : <p className="muted">{W.loading}</p>}</>
  return (
    <div className="fleet hig">
      <div className="row">{whose === 'all' ? <h1>{B.title}</h1> : <h2 className="big">{B.titles[whose]}</h2>}{cap.at && <span className="muted right" role="status">{B.updated} {ago(now - cap.at)}</span>}</div>
      {error && <p className="error" role="alert">{error}</p>}
      {units.length === 0 ? <p className="card empty">{left ? B.allLeft : W.empty.machines}</p> : (
        <>
          <div className="stats">
            <div className="card lead-stat"><span className="muted">{B.inUse}</span><b>{pct(all.use, on)}%</b>
              <Bar use={all.use} held={all.held} total={on} label={`${all.use} ${B.of} ${on}`} />
              <span className="muted">{whole(all.use)} {B.of} {whole(on)} {B.gpus}</span></div>
            {([['free', all.free], ['held', all.held], ['off', all.off]] as [State, number][]).map(([s, n]) => (
              <div className="card" key={s}><span className="muted"><i className={`dot ${s}`} />{B.states[s]}</span><b>{whole(n)}</b>
                <span className="muted">{s === 'free' ? `${whole(units.reduce((x, u) => x + u.later, 0))} ${B.inAnHour}` : B.gpus}</span></div>
            ))}
          </div>

          <h3>{B.byType}</h3>
          <div className="scroll"><table className="pools">
            <thead><tr><th>{B.type}</th><th className="wide">{B.inUse}</th><th className="n">{B.total}</th><th className="n">{B.states.use}</th><th className="n">{B.states.held}</th>
              <th className="n">{B.states.free}</th><th className="n">{B.later}</th><th className="n">{B.states.off}</th></tr></thead>
            <tbody>{pools.map(p => (
              <tr key={p.name}><td><b>{p.name}</b></td>
                <td><div className="row nowrap"><Bar use={p.use} held={p.held} total={p.gpus - p.off} label={`${pct(p.use, p.gpus - p.off)}%`} /><span className="n">{pct(p.use, p.gpus - p.off)}%</span></div></td>
                <td className="n">{whole(p.gpus)}</td><td className="n">{whole(p.use)}</td><td className="n">{whole(p.held)}</td><td className="n"><b>{whole(p.free)}</b></td>
                <td className="n">{whole(p.later)}</td><td className="n">{whole(p.off)}</td></tr>
            ))}</tbody>
          </table></div>

          <h3>{B.map}</h3>
          <div className="row mapbar">
            <select aria-label={B.type} value={type} onChange={e => setType(e.target.value)}><option value="">{B.allTypes}</option>{pools.map(p => <option key={p.name}>{p.name}</option>)}</select>
            <select aria-label={B.show} value={only} onChange={e => setOnly(e.target.value as State | '')}><option value="">{B.anyState}</option>{STATES.map(s => <option key={s} value={s}>{B.states[s]}</option>)}</select>
            <span className="legend right">{STATES.map(s => <span key={s}><i className={`dot ${s}`} />{B.states[s]}</span>)}</span>
          </div>
          {shown.filter(p => p.us.length).map(p => (
            <section key={p.name} className="pool">
              <h4>{p.name} <span className="muted">{whole(p.us.length)} {p.us.length === 1 ? B.machine : B.machines}</span></h4>
              <div className={`map ${size}`} onMouseLeave={() => setTip(null)}>{p.us.map(u => (
                <button key={u.id} className={`unit ${u.state}${picked === u.id ? ' picked' : ''}`} aria-label={`${u.name}: ${u.doing}, ${u.use} ${B.of} ${u.gpus} ${B.gpus} ${B.states.use}`}
                  style={u.gpus > 1 && u.state !== 'off' ? { '--to-use': `${100 * u.use / u.gpus}%`, '--to-held': `${100 * (u.use + u.held) / u.gpus}%` } as CSSProperties : undefined}
                  data-many={u.gpus > 1 || undefined} onClick={() => setPicked(picked === u.id ? null : u.id)}
                  onMouseEnter={e => { const b = e.currentTarget.getBoundingClientRect(); setTip({ x: b.left + b.width / 2, y: b.top, u }) }}>
                  {size === 'big' && <MachineTile m={u.m} name={u.name} doing={u.doing} />}
                  {size === 'mid' && <span>{u.gpus > 1 ? `${u.use}/${u.gpus}` : ''}</span>}
                </button>
              ))}</div>
            </section>
          ))}
          {count === 0 && <p className="muted">{B.noneMatch}</p>}
          {left > 0 && <p className="muted">{left} {left === 1 ? B.leftOne : B.leftMany}</p>}
        </>
      )}
      {tip && size !== 'big' && (
        <div className="tip" style={{ left: tip.x, top: tip.y }}><b>{tip.u.name}</b><br />{tip.u.doing}{tip.u.gpus > 1 && ` · ${tip.u.use} ${B.of} ${tip.u.gpus} ${B.gpus} ${B.states.use.toLowerCase()}`}</div>
      )}
      {sel && (
        <aside className="drawer" aria-label={sel.name}>
          <button className="right" onClick={() => setPicked(null)}>{W.registerDialog.close}</button>
          {sel.m && sel.m.via !== 'import' ? <MachineCard m={sel.m} /> : (
            <section className="card machine"><h3>{sel.name}</h3><p>{sel.type}</p>
              <Bar use={sel.use} held={sel.held} total={sel.gpus} label={`${sel.use} ${B.of} ${sel.gpus}`} />
              <dl className="facts">{STATES.map(s => <div key={s}><dt>{B.states[s]}</dt><dd>{sel[s]} {B.gpus}</dd></div>)}</dl></section>
          )}
        </aside>
      )}
    </div>
  )
}

function sum(us: Unit[]) {
  const t = { gpus: 0, use: 0, held: 0, free: 0, off: 0, later: 0 }
  for (const u of us) { t.gpus += u.gpus; t.use += u.use; t.held += u.held; t.free += u.free; t.off += u.off; t.later += u.later }
  return t
}
