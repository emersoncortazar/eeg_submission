// What one connected machine is, what it is doing, and how well, from its own heartbeats. Opened from the Board.
import { dollars } from '../laptop'
import { chipName } from '../format'
import type { Machine } from '../types'
import { W } from '../words'
import { pickMeters, type MeterKey, type Readings } from '../tileMeters'

const N = W.now
const whole = (n: number) => Math.round(n).toLocaleString('en-US')

function Meter({ label, pct }: { label: string; pct?: number }) {
  if (pct === undefined) return null
  return <label className="meter"><span>{label}<b>{Math.round(pct)}%</b></span><progress value={pct} max={100} /></label>
}

export function MachineCard({ m }: { m: Machine }) {
  const live = m.live ?? {}, specs = m.specs ?? {}, job = m.jobs?.[0]
  const training = m.running === 'training'
  const lastOnGpu = m.last_training?.note?.includes('on the graphics chip') ?? false
  const last = m.last_training?.steps_per_s ?? null
  const tested = live.model ? m.tested?.[live.model] : undefined
  const facts: [string, string | undefined][] = [
    // A browser names only the graphics chip; an agent names the processor even when 'chip' is a GPU.
    [N.graphics, chipName(specs.graphics ?? (m.via === 'browser' ? m.chip : null))],
    [N.processor, specs.processor ?? (m.via === 'browser' || m.has_nvidia ? undefined : m.chip ?? undefined)],
    [N.memory, m.memory_gb === null ? (specs.memory_about_gb ? `${N.about} ${specs.memory_about_gb} GB (${N.estimate})` : undefined) : `${m.memory_gb} GB`],
    [N.cores, specs.cores?.toString()], [N.system, m.os ?? undefined],
  ]
  const model = job?.kind === 'train' ? null : job?.model_id
  return (
    <section className="card machine">
      <h3>{m.name}</h3>
      {m.via !== 'import' && <p>{m.operator_price_per_hour == null ? W.match.noPrice :
        <><strong>{dollars(m.operator_price_per_hour)}</strong> {W.rent.perHour} <span className="tag">{W.rent.rate}</span></>}</p>}
      <p><b>{N.states[m.running ?? 'idle'] ?? m.running}</b>{model && m.running !== 'idle' && `: ${model}`}</p>
      {live.runs_on && <p className="muted">{live.runs_on === 'gpu' ? N.onGpu : N.onCpu}</p>}
      {training && live.steps_per_s !== undefined && (
        <>
          <p className="speed"><b>{whole(live.steps_per_s)}</b> {N.steps} <span className="tag">measured</span></p>
          {last && lastOnGpu === (live.runs_on === 'gpu') ? <p className="muted">{whole(100 * live.steps_per_s / last)}% {N.same} ({whole(last)})</p> : null}
          {live.seconds_done !== undefined && live.seconds_total !== undefined && (
            <label className="meter"><span>{N.time}<b>{Math.round(live.seconds_done)} of {Math.round(live.seconds_total)} s</b></span>
              <progress value={live.seconds_done} max={live.seconds_total} /></label>
          )}
          {live.error !== undefined && <p className="muted">{N.error}: {live.error < 0.0001 ? N.tiny : live.error}</p>}
        </>
      )}
      {!training && m.tokens_per_s !== null && (
        <>
          <p className="speed"><b>{m.tokens_per_s}</b> {N.tokens} <span className="tag">measured</span></p>
          <p className="muted">{N.lastAnswer}{tested ? `, ${whole(100 * m.tokens_per_s / tested)}% ${N.tested} ${tested}` : ''}</p>
        </>
      )}
      {!training && m.tokens_per_s === null && last !== null && <p className="muted">{N.lastRun}: {whole(last)} {N.steps}</p>}
      <Meter label={N.gpuUse} pct={live.gpu_pct} />
      <Meter label={N.gpuMemoryUse} pct={live.gpu_memory_pct} />
      <Meter label={N.processorUse} pct={live.processor_pct} />
      <Meter label={N.memoryUse} pct={live.memory_pct} />
      {live.gpu_temp_c !== undefined && <p className="muted">{N.heat}: {live.gpu_temp_c} °C</p>}
      {live.processor_pct === undefined && live.memory_pct === undefined && <p className="muted">{m.via === 'browser' ? N.noLoad : N.oldAgent}</p>}
      <dl className="facts">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v ?? N.unknown}</dd></div>)}</dl>
    </section>
  )
}

/** The same facts, short enough for a tile on the Board: rate, state, how busy, and what the machine is. Display only. */
const METER_LABEL: Record<MeterKey, string> = { gpu: N.gpuShort, gpuMemory: N.gpuMemoryShort, processor: N.processorShort, memory: N.memoryShort }
// The bars each card showed last time, so a card keeps its bars until another one is clearly busier.
const lastPicked = new Map<number | string, MeterKey[]>()

export function MachineTile({ m, name, doing }: { m?: Machine; name: string; doing: string }) {
  const live = m?.live ?? {}, specs = m?.specs ?? {}
  const graphics = m && chipName(specs.graphics ?? (m.via === 'browser' || m.has_nvidia ? m.chip : null))?.replace(/\((R|TM)\)/g, '').trim()
  const memory = !m ? undefined : m.memory_gb !== null ? `${m.memory_gb} GB` : specs.memory_about_gb ? `${N.about} ${specs.memory_about_gb} GB` : undefined
  const readings: Readings = { gpu: live.gpu_pct, gpuMemory: live.gpu_memory_pct, processor: live.processor_pct, memory: live.memory_pct }
  const key = m ? m.id : name
  const picked = pickMeters(readings, lastPicked.get(key))
  lastPicked.set(key, picked)
  const shown = picked.map(k => [METER_LABEL[k], readings[k] as number] as [string, number])
  return (
    <>
      <b>{name}</b>
      <span className="tile-state">{doing}</span>
      {m && m.via !== 'import' && <span className="tile-rate">{m.operator_price_per_hour == null ? N.noRate : <><strong>{dollars(m.operator_price_per_hour)}</strong> {W.rent.perHour}</>}</span>}
      {shown.length > 0 && <span className="tile-meters">{shown.map(([k, v]) => (
        <span key={k} className="tile-meter" title={`${k}: ${Math.round(v)}%`}><span>{k}</span><i><i style={{ width: `${Math.min(100, Math.max(0, v))}%` }} /></i><span>{Math.round(v)}%</span></span>
      ))}</span>}
      {m && m.via !== 'import' && <span className="tile-specs">{[graphics, memory, m.os].filter(Boolean).join(' · ') || N.unknown}</span>}
    </>
  )
}
