const d = (iso: string) => new Date(iso.length === 10 ? iso + 'T00:00:00Z' : iso)
export const longDate = (iso: string) =>
  d(iso).toLocaleDateString('en-US', { month: 'long', day: 'numeric', timeZone: 'UTC' })
export const shortDate = (iso: string) =>
  d(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' })
export const money = (n: number, cents = false) =>
  '$' + n.toLocaleString('en-US', { minimumFractionDigits: cents ? 2 : 0, maximumFractionDigits: cents ? 2 : 0 })
export const gpus = (list: { chip: string; count: number }[]) =>
  list.map(g => `${g.count} x ${g.chip}`).join(' + ')
export function timeLeft(iso: string, now = Date.now()): string | null {
  const ms = d(iso).getTime() - now
  if (ms <= 0) return null
  const h = Math.floor(ms / 36e5), m = Math.floor((ms % 36e5) / 6e4)
  return h > 0 ? `${h} h ${m} min` : `${m} min`
}
export function ago(ms: number): string {
  const s = Math.max(0, Math.round(ms / 1000))
  return s < 60 ? `${s} seconds ago` : `${Math.round(s / 60)} minutes ago`
}
/** Monday of the current week, in UTC, so every user sees the same week. */
export function thisMonday(): string {
  const t = new Date(); const day = (t.getUTCDay() + 6) % 7
  return new Date(Date.UTC(t.getUTCFullYear(), t.getUTCMonth(), t.getUTCDate() - day)).toISOString().slice(0, 10)
}
