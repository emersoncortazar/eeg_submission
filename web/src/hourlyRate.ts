// Parse decimal strings as integers. An empty or malformed input must never become a free listing.
function units(text: string, places: number): number | null {
  const s = text.trim()
  if (!/^(?:\d+\.?\d*|\.\d+)$/.test(s)) return null
  const [whole, decimals = ''] = s.split('.')
  if (decimals.length > places) return null
  const n = Number(whole + decimals.padEnd(places, '0'))
  return Number.isSafeInteger(n) ? n : null
}

const MAX = 10_000 // Same USD/hour limit as PUT /machines/{id}/price.

export function hourlyRate(text: string): number | null {
  const value = units(text, 4)
  return value !== null && value <= MAX * 10_000 ? value / 10_000 : null
}

/** Lowest cent per hour that meets the operator's target gross margin. No assumed inputs. */
export function suggestedRate(costText: string, marginText: string): number | null {
  const cost = units(costText, 4), margin = units(marginText, 2)
  if (!cost || cost > MAX * 10_000 || margin === null || margin >= 10_000) return null
  // Cost in ten-thousandths of a dollar, margin in basis points. Round up once, in cents.
  const cents = Math.ceil(cost * 100 / (10_000 - margin))
  return cents <= MAX * 100 ? cents / 100 : null
}
