import type { LaptopPreview, LaptopRequest, LaptopSpeed, LaptopTerms } from './types.ts'
import type { W } from './words.ts'

export type Task = keyof typeof W.rent.tasks

/** Request shape only. Never send the visitor's text while comparing laptops. */
export function requirements(task: Task, seconds: number, model: string, feel: LaptopSpeed): LaptopRequest {
  return task === 'train' ? { kind: 'train', seconds } :
    { kind: 'answer', model_id: model || null, feel, sample: task === 'summarize' ? 'long' : 'short' }
}

/** Small jobs cost fractions of a cent. Only a deliberately zero rate should read as free. */
export function dollars(value: number) {
  if (value > 0 && value < 0.000001) return '<$0.000001'
  return value.toLocaleString('en-US', {
    style: 'currency', currency: 'USD', minimumFractionDigits: 2,
    maximumFractionDigits: value < 0.01 ? 6 : 4,
  })
}

export const durationCost = (rate: number, seconds: number) => dollars(rate * seconds / 3600)

// Only the first match has a reservable quote. The server puts the other matches in rate order.
export function compareRates({ best, alternatives, counts }: LaptopPreview) {
  if (!best) return null
  const { price_per_hour: rate, seconds, minutes } = best.quote
  const rows = [
    { name: best.name, model_id: best.model_id, price_per_hour: rate },
    ...alternatives,
  ]
  // "Any tested model" may mix models. Compare to the next match for this model
  // or training run, including ties. Don't skip a tie to advertise larger savings.
  const next = alternatives.find(a => a.model_id === best.model_id)
  const tied = alternatives[0]?.price_per_hour === rate
  const savings = !tied && next && next.price_per_hour > rate
    ? { name: next.name, reference: next.price_per_hour, amount: next.price_per_hour - rate,
        percent: savingsPercent(rate, next.price_per_hour) }
    : null
  return {
    rows, available: counts.available ?? rows.length, seconds: seconds ?? minutes * 60,
    savings, tied,
  }
}

function savingsPercent(rate: number, reference: number) {
  if (rate === 0) return '100%'
  const pct = Math.round((reference - rate) / reference * 1000) / 10
  if (pct === 0) return '<0.1%'
  if (pct === 100) return '>99.9%'
  return pct + '%'
}

export function heldSeconds(terms: LaptopTerms, start: string, end: string) {
  return Math.max(0, Math.min(terms.minutes * 60, Math.floor((Date.parse(end) - Date.parse(start)) / 1000)))
}
