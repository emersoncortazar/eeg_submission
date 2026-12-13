// A deal's length in real units. The server counts whole periods (PERIOD_MINUTES each, from GET /status),
// so the desk picks minutes, hours, days or weeks and this turns them into periods, rounding up.
export type Unit = 'minutes' | 'hours' | 'days' | 'weeks'
export const MAX_PERIODS = 520           // the server's limit in api/capacity/routes.py window()
export const UNIT_MINUTES: Record<Unit, number> = { minutes: 1, hours: 60, days: 1440, weeks: 10080 }

/** Units that make sense for this period length: never finer than one period, and at least one must fit. */
export function unitsFor(periodMinutes: number): Unit[] {
  const all = Object.keys(UNIT_MINUTES) as Unit[]
  const ok = all.filter(u => {
    const m = UNIT_MINUTES[u]
    return m <= MAX_PERIODS * periodMinutes && (m >= periodMinutes || (u === 'minutes' && periodMinutes < 60))
  })
  return ok.length ? ok : ['weeks']
}

/** Whole periods covering this length, at least 1. */
export function toPeriods(amount: number, unit: Unit, periodMinutes: number): number {
  if (!Number.isFinite(amount) || amount <= 0) return 1
  return Math.max(1, Math.ceil((amount * UNIT_MINUTES[unit]) / periodMinutes - 1e-9))
}

/** The largest amount of this unit the server accepts. */
export const maxAmount = (unit: Unit, periodMinutes: number) =>
  Math.floor((MAX_PERIODS * periodMinutes) / UNIT_MINUTES[unit])

/** The smallest step of this unit: one period when the unit is minutes, otherwise 1. */
export const stepFor = (unit: Unit, periodMinutes: number) => unit === 'minutes' ? periodMinutes : 1

/** A starting length: 30 minutes on short periods, otherwise one of the largest unit offered. */
export function defaultLength(periodMinutes: number): { amount: number; unit: Unit } {
  const units = unitsFor(periodMinutes)
  if (units.includes('minutes')) return { amount: Math.max(30, periodMinutes), unit: 'minutes' }
  return { amount: 1, unit: units[0] }
}

/** Plain words for what the server will hold, e.g. "30 minutes", "2 hours", "3 weeks". */
export function spoken(periods: number, periodMinutes: number): string {
  const m = periods * periodMinutes
  const say = (n: number, one: string) => `${+n.toFixed(1)} ${n === 1 ? one : one + 's'}`
  if (m % 10080 === 0) return say(m / 10080, 'week')
  if (m % 1440 === 0) return say(m / 1440, 'day')
  if (m >= 120) return say(m / 60, 'hour')
  return say(m, 'minute')
}
