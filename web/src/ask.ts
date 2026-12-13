// Reads what a person typed about their customer and fills the four things POST /match needs.
// Plain pattern matching, no language model. It only fills the form: the server makes the recommendation.
export type Need = { kind?: string; model_id?: string; users?: number; feel?: string }
export const SLOTS = ['kind', 'model_id', 'users', 'feel'] as const
export type Slot = (typeof SLOTS)[number]
export type Model = { id: string; name: string; params_billion: number }

/** The next thing still to ask for, or null when the form is full. */
export const missing = (n: Need): Slot | null => SLOTS.find(s => n[s] === undefined) ?? null

// Checked in this order: the more specific uses first.
const KINDS: [string, RegExp][] = [
  ['summarize', /summar|digest|condens|tl;?dr|shorten/],
  ['code', /\bcod(e|es|ing)\b|program|developer|copilot|software/],
  ['lookup', /document|\bdocs?\b|\bpdfs?\b|knowledge|retriev|\brag\b|search|manuals?\b|\bfiles?\b|wiki|contracts?\b|polic(y|ies)/],
  ['chat', /chat|assistant|conversation|companion/],
  ['qa', /q\s*&\s*a|\bqa\b|faq|question|helpdesk|help desk|support/],
]

function readKind(t: string): string | undefined {
  return KINDS.find(([, re]) => re.test(t))?.[0]
}

export const hasModelSize = (text: string) => /\d+(?:\.\d+)?\s*b(?:illion)?\b/i.test(text)

/** The models a message could mean: one when it is clear, several for just "llama", none when it names no model. */
function pool(t: string, models: Model[]): Model[] {
  const exact = models.find(m => t.includes(m.id.toLowerCase()) || t.includes(m.name.toLowerCase()))
  if (exact) return [exact]
  const size = (m: Model) => m.name.split(' ').pop()!.toLowerCase().replace(/b$/, '')            // "70b" -> "70"
  const family = (m: Model) => m.name.split(' ')[0].toLowerCase().replace(/[\d.]+$/, '')          // "Qwen2.5" -> "qwen"
  const sized = models.filter(m => new RegExp(`(^|[^\\d.])${size(m)}\\s*b(illion)?\\b`).test(t))
  const named = models.filter(m => t.includes(family(m)))
  if (!hasModelSize(t)) return named
  // "Llama 14B" must never turn into a 14B model from another family.
  return named.length ? sized.filter(m => named.includes(m)) : sized
}

function readModel(t: string, models: Model[], asking: boolean): string | undefined {
  const found = pool(t, models)
  if (found.length === 1) return found[0].id
  if (!found.length && hasModelSize(t)) return undefined
  // Several match, or none: "the smallest Llama", or just "the biggest" when this is the question being asked.
  const from = found.length ? found : asking || /\bmodels?\b/.test(t) ? models : []
  const bySize = [...from].sort((a, b) => a.params_billion - b.params_billion)
  if (/small|cheap|light|tiny|little/.test(t)) return bySize[0]?.id
  if (/big|large|best|strong|powerful|smart/.test(t)) return bySize[bySize.length - 1]?.id
  return undefined
}

/** When a message names a family with several models ("llama"), those models, so the next question can ask which. */
export function unsure(text: string, models: Model[]): Model[] {
  const found = pool(text.toLowerCase(), models)
  return found.length > 1 ? found : []
}

// Precision is a separate control. Its digits must never answer the people question.
export function splitPrecision(text: string) {
  const fullSize = /\b(?:(?:bf|fp|int)[- ]?16|16[- ]?bits?|full[- ]precision|(?:no|without) quanti[sz]ation)\b/i.test(text)
  const words = text.replace(/\b(?:(?:bf|fp|int)[- ]?(?:16|8|4)|(?:16|8|4)[- ]?bits?|full[- ]precision|(?:no|without) quanti[sz]ation)\b/gi, ' ').trim()
  return { fullSize, words }
}

const TIMES: Record<string, number> = { k: 1e3, thousand: 1e3, m: 1e6, million: 1e6 }
// Use the same clues when extracting a number and when deciding what that number means.
const AT_ONCE = /\b(?:at (?:once|a time|(?:any |a )?given time|the same (?:time|moment))|same (?:time|moment)|concurrent(?:ly)?|simultaneous(?:ly)?)\b/i
const PER_DAY = /\b(?:daily|(?:a|each|every|per) day)\b|\/day\b/i
const PEOPLE = 'people|persons?|users?|customers?|employees|seats?|staff|agents?|students?|developers?|engineers?|reps?|clients?|visitors?|members?|humans?|' + AT_ONCE.source

// A daily total is spread across an eight-hour workday. The busiest hour has
// 1.7 times average demand and each active user sends one message per 100 seconds.
export const atOnceFrom = (daily: number, each: number) => Math.max(1, Math.round(daily * each / (8 * 3600) * 1.7 * 100))

/** Explicit units override the control. A bare number answers the current question. */
export function headcount(text: string, count: number, byDay: boolean, each: number) {
  const t = peopleText(text)
  const peak = AT_ONCE.test(t), daily = PER_DAY.test(t)
  if ((peak && daily) || userCounts(t).some(n => n !== count)) return null
  if (peak || (!daily && !byDay)) return { users: count, daily: undefined }
  return { users: atOnceFrom(count, each), daily: count }
}

// A reader asked for simultaneous use may leave a daily count blank. Keep the
// number the person actually typed when the units and headcount are explicit.
export function statedUsers(text: string) {
  const t = peopleText(text)
  return AT_ONCE.test(t) || PER_DAY.test(t) ? userCounts(t)[0] : undefined
}

const COUNT = '(\\d+(?:\\.\\d+)?)\\s*(k|thousand|million|m)?'
const HEADS = new RegExp(`\\b${COUNT}(?:\\s+(?:[a-z-]+\\s+){0,2}(?:${PEOPLE})\\b|\\s*(?:${PER_DAY.source}))`, 'g')
const RANGE_START = new RegExp(`\\b${COUNT}\\s*(?:or|to|[-–])\\s*(?=${HEADS.source})`, 'g')
const GROUPS = new RegExp(`(?:team|company|staff|group|office) of (?:about |around |roughly )?${COUNT}\\b`, 'g')
const BARE = new RegExp(`^(?:about |around |roughly )?${COUNT}[.!?]?$`)

// Remove both the number and its units so "$500/day" cannot make concurrent users daily.
const PRICE = /(?:[$€£]|\b(?:usd|eur|gbp|budget(?: of)?))\s*\d+(?:\.\d+)?[km]?\b/
const AMOUNT = /\b\d+(?:\.\d+)?\s*(?:gpus?|hours?|hrs?|tokens?|dollars?|messages?|requests?|prompts?)\b/
const NON_USERS = new RegExp(`(?:${PRICE.source}|${AMOUNT.source})(?:\\s*(?:${PER_DAY.source}))?`, 'g')

function peopleText(text: string) {
  return splitPrecision(text).words.toLowerCase().replace(/\s+/g, ' ')
    .replace(/(\d),(?=\d{3})/g, '$1')                                   // 1,000 -> 1000
    .replace(NON_USERS, ' ')
    .replace(/\b\d+(\.\d+)?\s*b(illion)?\b/g, ' ')                      // a model's size, "70b"
    .replace(/\b\d+\.\d+\b(?!\s*(k|m|thousand|million)\b)/g, ' ')       // a model's version, "3.3"
    .replace(/\ba (hundred|thousand|million)\b/g, (_, w) => ({ hundred: '100', thousand: '1000', million: '1000000' })[w as string]!)
    .replace(/\ba dozen\b/g, '12').trim()
}

function userCounts(t: string, asking = false): number[] {
  const matches = [...t.matchAll(HEADS), ...t.matchAll(GROUPS), ...t.matchAll(RANGE_START)]
  // Only a standalone number may answer the people question without units.
  const bare = asking && BARE.exec(t)
  if (bare) matches.push(bare)
  return matches.map(m => Math.round(Number(m[1]) * (TIMES[m[2] ?? ''] ?? 1)))
    .filter(n => n >= 1 && n <= 1_000_000)
}

function readFeel(t: string, asking: boolean): string | undefined {
  if (/\bfast|quick|instant|real[- ]?time|snappy|immediate|low[- ]latency|rapid|responsive/.test(t)) return 'fast'
  if (/relax|\bslow|no rush|not urgent|batch|overnight|does ?n.?t matter|do ?n.?t care|can wait|patient/.test(t)) return 'relaxed'
  if (/\bnormal|standard|regular|average|typical|medium/.test(t)) return 'normal'
  if (asking && /\bfine\b|\bokay\b|\bok\b|whatever|usual|default|middle/.test(t)) return 'normal'
  return undefined
}

/** Everything one message says, whichever question was being asked. `asking` lets a bare answer ("200") count. */
export function read(text: string, models: Model[], asking: Slot | null, fields?: Need): Need {
  const t = text.toLowerCase()
  const out: Need = fields ? { ...fields } : { kind: readKind(t), feel: readFeel(t, asking === 'feel') }
  // Check literal sizes and counts even when a language model read the message.
  if (!fields || hasModelSize(t)) out.model_id = readModel(t, models, asking === 'model_id')
  const users = userCounts(peopleText(t), asking === 'users')[0]
  if (users !== undefined || /\d/.test(t)) out.users = users
  for (const s of SLOTS) if (out[s] === undefined) delete out[s]
  return out
}
