import { money } from './format.ts'

// The Lightning comparison and budget in the API use a 30-day month.
export const MONTH_HOURS = 30 * 24
export const quoteMoney = (n: number) => money(n, !Number.isInteger(Math.round(n * 100) / 100))

/** per_hour already covers all GPUs. Only the illustrative runtime changes here. */
export function runtimeCost(hourly: number, hours: string) {
  if (!/^\d+$/.test(hours) || Number(hours) > MONTH_HOURS) return null
  return Math.round(hourly * 100) * Number(hours) / 100
}
