import type { LaptopRequest, LaptopSpeed, LaptopTerms } from './types.ts'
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

export function heldSeconds(terms: LaptopTerms, start: string, end: string) {
  return Math.max(0, Math.min(terms.minutes * 60, Math.floor((Date.parse(end) - Date.parse(start)) / 1000)))
}
