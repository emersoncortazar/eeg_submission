// One function per request. Reads VITE_API_URL. VITE_USE_FAKE=true returns the files in ./fake.
import type {
  Capacity, Deal, DealCreated, DealRequest, MatchRequest, MatchResult, Partner, Plan, PriceToWin,
} from './types'

const BASE = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '')
export const USE_FAKE = import.meta.env.VITE_USE_FAKE !== 'false'
export const USE_LLM = import.meta.env.VITE_USE_LLM === 'true'

const fakes = import.meta.glob('./fake/*.json', { import: 'default' })
const PASSCODE_KEY = 'vitals-desk-passcode'
export const getPasscode = () => sessionStorage.getItem(PASSCODE_KEY) ?? ''
export const setPasscode = (p: string) => sessionStorage.setItem(PASSCODE_KEY, p)

export class ApiError extends Error {
  code: string
  earliest?: string
  constructor(message: string, code = 'error', earliest?: string) {
    super(message); this.code = code; this.earliest = earliest
  }
}

type Who = { token?: string; desk?: boolean }

async function call<T>(method: string, path: string, fakeName: string, who: Who = {}, body?: unknown): Promise<T> {
  if (USE_FAKE) {
    await new Promise(r => setTimeout(r, 300))
    const load = fakes[`./fake/${fakeName}.json`]
    if (!load) throw new ApiError('No fake file for ' + fakeName)
    return structuredClone(await load()) as T
  }
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (who.token) headers['X-Partner-Token'] = who.token
  if (who.desk) headers['X-Desk-Passcode'] = getPasscode()
  let res: Response
  try {
    res = await fetch(BASE + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) })
  } catch {
    throw new ApiError('The server cannot be reached right now. Try again in a moment.', 'unreachable')
  }
  const data = await res.json().catch(() => null)
  if (!res.ok) throw new ApiError(data?.error ?? 'Something went wrong on the server.', data?.code, data?.earliest)
  return data as T
}

/** Accepts a bare number or a wrapped { value, unit, tag } and returns the number. */
export const num = (x: unknown): number =>
  typeof x === 'number' ? x : (x as { value: number } | null)?.value ?? NaN

export const match = (token: string, req: MatchRequest) =>
  call<MatchResult>('POST', '/match', 'match', { token }, req)
export const registerDeal = (token: string, req: DealRequest) =>
  call<DealCreated>('POST', '/deals', 'deal-created', { token }, req)
export const myDeals = (token: string) =>
  call<{ deals: Deal[] }>('GET', '/deals', 'deals', { token })
export const allDeals = () => call<{ deals: Deal[] }>('GET', '/deals', 'deals', { desk: true })
export const partners = () => call<{ partners: Partner[] }>('GET', '/partners', 'partners', { desk: true })
export const capacity = (from: string, weeks = 12) =>
  call<Capacity>('GET', `/capacity?from=${from}&weeks=${weeks}`, 'capacity', { desk: true })
export const plan = (weeks = 12) => call<Plan>('GET', `/plan?weeks=${weeks}`, 'plan', { desk: true })
export const priceToWin = () => call<PriceToWin>('GET', '/price-to-win', 'price-to-win', { desk: true })

/** The language model step. Only ever returns form fields, never a GPU or a price. */
export async function parseText(text: string): Promise<unknown> {
  if (USE_FAKE) return null
  const res = await fetch('/.netlify/functions/parse', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }),
  }).catch(() => null)
  const data = await res?.json().catch(() => null)
  if (!res?.ok || data?.error) throw new ApiError(data?.error ?? 'The request could not be read.', 'parse')
  return data
}
