const d = (iso: string) => new Date(iso.length === 10 ? iso + 'T00:00:00' : iso)
export const longDate = (iso: string) => d(iso).toLocaleDateString('en-US', { month: 'long', day: 'numeric' })
export const clock = (iso: string) => d(iso).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })
/** A time of day when periods are shorter than a day, otherwise a date. */
export const when = (iso: string, periodMinutes: number) =>
  periodMinutes < 1440 ? clock(iso) : d(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
export const whenLong = (iso: string, periodMinutes: number) => (periodMinutes < 1440 ? clock(iso) : longDate(iso))
export function length(periods: number, periodMinutes: number): string {
  if (periodMinutes === 10080) return `${periods} ${periods === 1 ? 'week' : 'weeks'}`
  const m = periods * periodMinutes
  return m < 120 ? `${m} minutes` : `${+(m / 60).toFixed(1)} hours`
}
export const periodName = (periodMinutes: number) =>
  periodMinutes === 10080 ? 'weeks' : `periods of ${periodMinutes} minutes`
export const money = (n: number, cents = false) =>
  '$' + n.toLocaleString('en-US', { minimumFractionDigits: cents ? 2 : 0, maximumFractionDigits: cents ? 2 : 0 })
export const gpus = (list: { chip: string; count: number }[]) => list.map(g => `${g.count} x ${g.chip}`).join(' + ')
export function timeLeft(iso: string, now = Date.now()): string | null {
  const ms = d(iso).getTime() - now
  if (ms <= 0) return null
  const h = Math.floor(ms / 36e5), m = Math.floor((ms % 36e5) / 6e4), s = Math.floor((ms % 6e4) / 1000)
  return h > 0 ? `${h} h ${m} min` : m > 0 ? `${m} min ${s} s` : `${s} s`
}
export function ago(ms: number): string {
  const s = Math.max(0, Math.round(ms / 1000))
  return s < 60 ? `${s} seconds ago` : `${Math.round(s / 60)} minutes ago`
}
/** Only the chip's own name from what a browser reports, such as "ANGLE (Apple, ANGLE Metal Renderer: Apple M4, Unspecified Version)". */
export function chipName(reported: string | null | undefined): string | undefined {
  if (!reported) return undefined
  const inside = /^ANGLE \((.*)\)$/.exec(reported)?.[1].split(', ')[1]
  return (inside ?? reported).replace(/^ANGLE Metal Renderer: /, '').replace(/ \(0x[0-9A-Fa-f]+\)/, '').replace(/ Direct3D.*$/, '').trim() || reported
}
