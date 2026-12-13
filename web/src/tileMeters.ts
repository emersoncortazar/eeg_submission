// Which two use bars a GPU card shows: the two that are moving most, so a machine busy on its processor
// does not look idle because its GPU sits at 0%. Presentation only: the values come straight from heartbeats.

export type MeterKey = 'gpu' | 'gpuMemory' | 'processor' | 'memory'
export const METER_ORDER: MeterKey[] = ['gpu', 'gpuMemory', 'processor', 'memory']
// A hidden bar replaces a shown one only once it is this many points higher, so cards do not flicker.
export const SWITCH_MARGIN = 5

export type Readings = Partial<Record<MeterKey, number>>

export function pickMeters(readings: Readings, previous?: MeterKey[]): MeterKey[] {
  const have = METER_ORDER.filter(k => typeof readings[k] === 'number' && Number.isFinite(readings[k]))
  if (have.length <= 2) return have
  const v = (k: MeterKey) => readings[k] as number
  // Busiest first; on a tie the fixed order wins, so an idle GPU machine shows GPU and GPU memory.
  const ranked = [...have].sort((a, b) => v(b) - v(a) || METER_ORDER.indexOf(a) - METER_ORDER.indexOf(b))
  let pick = ranked.slice(0, 2)
  const kept = (previous ?? []).filter(k => have.includes(k))
  if (kept.length === 2) {
    pick = [...kept]
    for (const k of ranked) {
      if (pick.includes(k)) continue
      const weakest = pick.reduce((a, b) => (v(a) <= v(b) ? a : b))
      if (v(k) >= v(weakest) + SWITCH_MARGIN) pick[pick.indexOf(weakest)] = k
    }
  }
  return METER_ORDER.filter(k => pick.includes(k))
}
