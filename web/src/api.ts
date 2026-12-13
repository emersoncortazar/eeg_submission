// One function per request. Reads VITE_API_URL.
// Stubs are development only: they need VITE_USE_STUBS=true and `npm run dev`. A build never includes them.
import { tabValue } from './tabValue'
import type {
  Capacity, CheckResult, Deal, DealCreated, DealRequest, DeskAction, Machine, MatchRequest, MatchResult, Partner, Plan,
  PriceToWin, SentJob, Status, Recommended, Chip, Prices, Rental, LaptopRequest, LaptopPreview, LaptopTerms } from './types'

// Unset in a build means the server that served this page; unset in development means the local server.
const BASE = (import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? 'http://localhost:8000' : '')).replace(/\/$/, '')
/** The address a machine should be told to join. */
export const serverAddress = () => BASE || window.location.origin
export const USE_STUBS = import.meta.env.DEV && import.meta.env.VITE_USE_STUBS === 'true'
export const USE_LLM = import.meta.env.VITE_USE_LLM === 'true'

const stubs: Record<string, () => Promise<unknown>> =
  import.meta.env.DEV ? import.meta.glob('./stubs/*.json', { import: 'default' }) : {}

const passcode = tabValue('vitals-desk-passcode')
export const getPasscode = () => passcode.read() ?? ''
export function setPasscode(p: string) {
  passcode.write(p || null)
  window.dispatchEvent(new Event('vitals-access'))
}

type MatchPrefill = {
  kind?: string; model_id?: string; users_at_peak?: number
  feel?: string; budget_per_month?: number; periods?: number; start?: string
}

export class ApiError extends Error {
  code: string
  earliest?: string
  prefill?: MatchPrefill
  constructor(message: string, code = 'error', earliest?: string, prefill?: MatchPrefill) {
    super(message); this.code = code; this.earliest = earliest
    this.prefill = prefill
  }
}

type Who = { token?: string; desk?: boolean; agent?: string; candidate?: string }

async function call<T>(method: string, path: string, stub: string | null, who: Who = {}, body?: unknown): Promise<T> {
  if (USE_STUBS) {
    await new Promise(r => setTimeout(r, 300))
    const load = stub ? stubs[`./stubs/${stub}.json`] : null
    if (!load) throw new ApiError('There is no stub for this request.', 'no_stub')
    return structuredClone(await load()) as T
  }
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (who.token) headers['X-Partner-Token'] = who.token
  if (who.desk) headers['X-Desk-Passcode'] = who.candidate ?? getPasscode()
  if (who.agent) headers['X-Agent-Token'] = who.agent
  let res: Response
  try {
    res = await fetch(BASE + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) })
  } catch {
    throw new ApiError('The server cannot be reached right now. Try again in a moment.', 'unreachable')
  }
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    // An old failed poll must not sign out a newer session.
    if (data?.code === 'bad_passcode' && who.desk && who.candidate === undefined &&
        headers['X-Desk-Passcode'] && headers['X-Desk-Passcode'] === getPasscode()) {
      setPasscode('')
      window.dispatchEvent(new Event('vitals-locked'))
    }
    throw new ApiError(data?.error ?? 'Something went wrong on the server.', data?.code ?? (res.status === 404 ? 'not_found' : undefined), data?.earliest, data?.prefill)
  }
  return data as T
}

/** Accepts a bare number or a wrapped { value, unit, tag } and returns the number. */
export const num = (x: unknown): number =>
  typeof x === 'number' ? x : (x as { value: number } | null)?.value ?? NaN

export const status = () => call<Status>('GET', '/status', 'status')
// /machines can be public. Check a read-only, desk-only route before saving anything.
export async function verifyDesk(candidate: string) {
  const feed = await call<{ latest: number }>('GET', '/events', null, { desk: true, candidate })
  return typeof feed?.latest === 'number'
}
export const match = (token: string, req: MatchRequest) => call<MatchResult>('POST', '/match', 'match', { token }, req)
export const registerDeal = (token: string, req: DealRequest) =>
  call<DealCreated>('POST', '/deals', 'deal-created', { token }, req)
export const myDeals = (token: string) => call<{ deals: Deal[] }>('GET', '/deals', 'deals', { token })
export const allDeals = () => call<{ deals: Deal[] }>('GET', '/deals', 'deals', { desk: true })
/** Asks the model an approved deal is running one question. The answer comes from that machine. */
export const tryDeal = (token: string, id: number, prompt: string) =>
  call<{ reply: string; tokens_per_s: unknown }>('POST', `/deals/${id}/try`, null, { token }, { prompt })
export const dealAction = (id: number, action: DeskAction) =>
  call<{ status: string }>('POST', `/deals/${id}/${action}`, null, { desk: true })
/** Takes a finished deal off the desk. Refused while the deal still holds a machine. */
export const removeDeal = (id: number) => call<{ ok: boolean }>('DELETE', `/deals/${id}`, null, { desk: true })
export const partners = () => call<{ partners: Partner[] }>('GET', '/partners', 'partners', { desk: true })
/** Removes a partner, its link and its finished deals. */
export const removePartner = (id: number) => call<{ ok: boolean }>('DELETE', `/partners/${id}`, null, { desk: true })
export const addPartner = (body: { name: string; kind: string; allocations: { chip: string; max_gpus: number }[] }) =>
  call<{ id: number; link: string }>('POST', '/partners', null, { desk: true }, body)
export const setAllocations = (id: number, allocations: { chip: string; max_gpus: number }[]) =>
  call<{ ok: boolean }>('PUT', `/partners/${id}/allocations`, null, { desk: true }, { allocations })
/** A deal registered from the desk on a seller's behalf (C22). */
export const deskDeal = (req: DealRequest) => call<DealCreated>('POST', '/deals', null, { desk: true }, req)
export const check = (req: { chip: string; count: number; start: string | null; periods: number }) =>
  call<CheckResult>('POST', '/check', null, { desk: true }, req)
export const setPrice = (id: number, price_per_hour: number | null) =>
  call<{ ok: boolean }>('PUT', `/machines/${id}/price`, null, { desk: true }, { price_per_hour })
export const templateUrl = () => BASE + '/template.xlsx'
export type ImportRowError = { sheet: string | null; row: number | null; reason: string; message: string }
export class ImportError extends ApiError {
  errors: ImportRowError[]
  constructor(message: string, code: string, errors: ImportRowError[]) { super(message, code); this.errors = errors }
}
/** C6/C29: sends the .xlsx file as the request body. Loads all of it or none of it. */
export async function importSheet(file: File) {
  let res: Response
  try {
    res = await fetch(BASE + '/import', { method: 'POST', body: file,
      headers: { 'Content-Type': 'application/octet-stream', 'X-Desk-Passcode': getPasscode() } })
  } catch {
    throw new ApiError('The server cannot be reached right now. Try again in a moment.', 'unreachable')
  }
  const data = await res.json().catch(() => null)
  if (!res.ok) throw new ImportError(data?.error ?? 'Something went wrong on the server.', data?.code ?? 'error', data?.errors ?? [])
  return data as { loaded: { machines: number; commitments: number; deals: number; partners: number } }
}
export const machines = () => call<{ machines: Machine[] }>('GET', '/machines', 'machines', { desk: true })
/** Takes a machine that has gone away off the board. Refused while it is connected or a deal names it. */
export const removeMachine = (id: number) => call<{ ok: boolean }>('DELETE', `/machines/${id}`, null, { desk: true })
export const joinInfo = () => call<{ join_code: string }>('GET', '/join-info', null, { desk: true })
/** Present the current token when a tab finishes its speed test and adds a model. */
export const joinMachine = (body: Record<string, unknown>, agent?: string) =>
  call<{ machine_id: number; agent_token: string }>('POST', '/agents/register', null, { agent }, body)
export const joinBeat = (agent: string, status: 'idle' | 'training' | 'testing' | 'loading' | 'running' = 'idle', jobId: number | null = null,
  tokensPerS: number | null = null, live: Record<string, unknown> = {}) =>
  call<{ ok: boolean }>('POST', '/agents/heartbeat', null, { agent }, { status, job_id: jobId, tokens_per_s: tokensPerS, live })
/** Sent as the tab closes, so its work moves to another machine at once. If it does not arrive, the server notices within 20 seconds. */
export const joinLeave = (agent: string) => {
  void fetch(`${BASE}/agents/heartbeat`, { method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json', 'X-Agent-Token': agent },
    body: JSON.stringify({ status: 'leaving', job_id: null, tokens_per_s: null }) }).catch(() => {})
}
export type AgentJob = { id: number; kind: string; seconds?: number; model_id?: string; prompt?: string }
export const postMeasurement = (agent: string, row: Record<string, unknown>) =>
  call<{ ok: boolean }>('POST', '/measurements', null, { agent }, row)
export const jobNext = (agent: string) => call<{ job: AgentJob | null }>('GET', '/agents/jobs/next', null, { agent })
export const jobReport = (agent: string, id: number, body: Record<string, unknown>) =>
  call<{ ok: boolean }>('POST', `/agents/jobs/${id}/status`, null, { agent }, body)
export const startTraining = (machineId: number, seconds: number) =>
  call<{ job_id: number }>('POST', `/machines/${machineId}/train`, null, { desk: true }, { seconds })
export const stopTraining = (machineId: number) =>
  call<{ ok: boolean }>('POST', `/machines/${machineId}/stop`, null, { desk: true })
export const sendJobs = (body: Record<string, unknown>) => call<{ job_ids: number[] }>('POST', '/jobs', null, { desk: true }, body)
export const recommend = (feel: string) => call<{ machines: Recommended[] }>('GET', `/recommend?feel=${feel}`, null, { desk: true })
/** Claude fills the recommendation form from one typed message. Fails when the server has no key or the model does not answer. */
export const readText = (text: string, need: object, asking: string | null) =>
  call<{ fields: { kind?: string; model_id?: string; users?: number; feel?: string }; say: string | null }>('POST', '/read', null, {}, { text, need, asking })
export const models = () => call<{ models: { id: string; name: string; params_billion: number }[] }>('GET', '/models', null)
export const chips = () => call<{ chips: Chip[] }>('GET', '/chips', null)
/** Prices and specs read from public pages. Fails with code not_found on a server that cannot read pages yet. */
export const prices = () => call<Prices>('GET', '/prices', null)
export const refreshPrices = () => call<Prices>('POST', '/prices/refresh', null, { desk: true })
// The preview never includes the text. A server without quotes must not run a legacy rental by mistake.
export const laptopPreview = (request: LaptopRequest) =>
  call<LaptopPreview>('POST', '/rent/quote', null, { desk: true }, request)
export const startRental = (job: Record<string, unknown>, quote: LaptopTerms, allow_switch: boolean) =>
  call<Rental>('POST', '/rent/start', null, { desk: true }, { ...job, quote, allow_switch })
export const getRental = (token: string) => call<Rental>('GET', `/rent/${token}`, null)
export const rentalJob = (token: string, body: Record<string, unknown>) => call<Rental>('POST', `/rent/${token}/jobs`, null, {}, body)
export const returnRental = (token: string) => call<Rental>('POST', `/rent/${token}/return`, null)
export const listJobs = () => call<{ jobs: SentJob[] }>('GET', '/jobs', null, { desk: true })
export const capacity = (periods = 12) => call<Capacity>('GET', `/capacity?periods=${periods}`, 'capacity', { desk: true })
export const plan = (periods = 12) => call<Plan>('GET', `/plan?periods=${periods}`, 'plan', { desk: true })
export const priceToWin = () => call<PriceToWin>('GET', '/price-to-win', null, { desk: true })

/** The language model step. Only ever returns form fields, never a GPU or a price. */
export async function parseText(text: string): Promise<unknown> {
  const res = await fetch('/.netlify/functions/parse', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }),
  }).catch(() => null)
  const data = await res?.json().catch(() => null)
  if (!res?.ok || data?.error) throw new ApiError(data?.error ?? 'The request could not be read.', 'parse')
  return data
}
