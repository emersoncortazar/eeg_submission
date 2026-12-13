// What the customer needs, as the form POST /match takes.
import type { Workload } from './types'

// Starting values from the plan, section 6.6. Tin tunes these; keep them in step with the server.
export const PRESETS: Record<string, { input: number; output: number; first: number; ms: number }> = {
  chat: { input: 1000, output: 250, first: 2, ms: 100 },
  qa: { input: 500, output: 150, first: 2, ms: 100 },
  lookup: { input: 4000, output: 300, first: 3, ms: 100 },
  summarize: { input: 8000, output: 500, first: 5, ms: 150 },
  code: { input: 2000, output: 500, first: 2, ms: 50 },
}
// Assumption, to confirm with Tin: relaxed allows 1.5 times the preset's time, fast allows half.
export const FEEL: Record<string, number> = { relaxed: 1.5, normal: 1, fast: 0.5 }

export const blank = { kind: 'chat', model_id: '', users: 1, feel: 'normal', budget: '', periods: 2 }

/** What the seller changed from what is typical for this kind of use. Anything left out stays typical. */
export type Details = { input?: number; output?: number; context?: number; bits?: number; budget?: number }

export function toWorkload(q: typeof blank, bits = 16, d: Details = {}): Workload {
  const p = PRESETS[q.kind], f = FEEL[q.feel]
  const input = d.input ?? p.input, output = d.output ?? p.output
  return {
    kind: q.kind, model_id: q.model_id.trim(), bits, users_at_peak: q.users,
    input_tokens: input, output_tokens: output, // What one request holds in memory is what it reads plus what it writes, unless the seller says the conversation is longer.
    context_tokens: Math.max(d.context ?? 0, input + output),
    ms_per_token: p.ms * f, first_token_s: p.first * f,
    budget_per_month: d.budget ?? (q.budget === '' ? null : Number(q.budget)), start: new Date().toISOString(), periods: q.periods,
  }
}
