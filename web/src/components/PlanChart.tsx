import { useState } from 'react'
import type { PointerEvent } from 'react'
import { when } from '../format'
import type { PlanChip } from '../types'

const W = 320, H = 132, L = 38, R = 10, T = 12, B = 22

/** One GPU type: expected free as a line, the likely range as a band, arrivals and the sell-out week marked. */
export function PlanChart({ chip, pm }: { chip: PlanChip; pm: number }) {
  const [hover, setHover] = useState<number | null>(null)
  const ws = chip.periods, n = ws.length
  const top = Math.max(1, ...ws.map(w => w.high)), bottom = Math.min(0, ...ws.map(w => w.low))
  const x = (i: number) => L + (i * (W - L - R)) / Math.max(1, n - 1)
  const y = (v: number) => T + ((top - v) * (H - T - B)) / (top - bottom)
  const line = ws.map((w, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(w.expected_free).toFixed(1)}`).join('')
  const band = ws.map((w, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(w.high).toFixed(1)}`).join('')
    + ws.map((_, i) => `L${x(n - 1 - i).toFixed(1)},${y(ws[n - 1 - i].low).toFixed(1)}`).join('') + 'Z'
  const out = chip.sell_out_week ? ws.findIndex(w => w.period === chip.sell_out_week) : -1
  const move = (e: PointerEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect()
    const px = ((e.clientX - box.left) / box.width) * W
    setHover(Math.max(0, Math.min(n - 1, Math.round(((px - L) / (W - L - R)) * (n - 1)))))
  }
  const h = hover === null ? null : ws[hover]
  return (
    <div className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" onPointerMove={move} onPointerLeave={() => setHover(null)}
        aria-label={`${chip.chip}: expected free over ${n} periods, from ${ws[0].expected_free} to ${ws[n - 1].expected_free}`}>
        <line className="axis" x1={L} x2={W - R} y1={y(0)} y2={y(0)} />
        <text className="tick" x={L - 6} y={y(0) + 4} textAnchor="end">0</text>
        <text className="tick" x={L - 6} y={y(top) + 4} textAnchor="end">{top}</text>
        <text className="tick" x={L} y={H - 6}>{when(ws[0].period, pm)}</text>
        <text className="tick" x={W - R} y={H - 6} textAnchor="end">{when(ws[n - 1].period, pm)}</text>
        <path className="band" d={band} />
        <path className="line" d={line} />
        {out >= 0 && <line className="out" x1={x(out)} x2={x(out)} y1={T} y2={H - B} />}
        {ws.map((w, i) => w.arrivals > 0 && (
          <g key={w.period}>
            <circle className="arrive" cx={x(i)} cy={y(w.expected_free)} r={4.5} />
            <text className="tick strong" x={x(i)} y={y(w.expected_free) - 9} textAnchor="middle">+{w.arrivals}</text>
          </g>
        ))}
        {hover !== null && <line className="cross" x1={x(hover)} x2={x(hover)} y1={T} y2={H - B} />}
        {hover !== null && h && <circle className="dot" cx={x(hover)} cy={y(h.expected_free)} r={4} />}
      </svg>
      <p className="tip" aria-hidden="true">
        {h ? <>From {when(h.period, pm)}: <b>{h.expected_free}</b> expected free, likely {h.low} to {h.high}{h.arrivals > 0 && `, ${h.arrivals} arrive`}</>
          : <>&nbsp;</>}
      </p>
    </div>
  )
}
