// What the customer needs, as the form POST /match takes.
import type { Workload } from './types'

// Starting values from the plan, section 6.6. Tin tunes these; keep them in step with the server.
const PRESETS: Record<string, { input: number; output: number; first: number; ms: number }> = {
  chat: { input: 1000, output: 250, first: 2, ms: 100 },
  qa: { input: 500, output: 150, first: 2, ms: 100 },
  lookup: { input: 4000, output: 300, first: 3, ms: 100 },
  summarize: { input: 8000, output: 500, first: 5, ms: 150 },
  code: { input: 2000, output: 500, first: 2, ms: 50 },
}
// Assumption, to confirm with Tin: relaxed allows 1.5 times the preset's time, fast allows half.
const FEEL: Record<string, number> = { relaxed: 1.5, normal: 1, fast: 0.5 }

export const blank = { kind: 'chat', model_id: '', users: 1, feel: 'normal', budget: '', periods: 2 }

export function toWorkload(q: typeof blank): Workload {
  const p = PRESETS[q.kind], f = FEEL[q.feel]
  return {
    kind: q.kind, model_id: q.model_id.trim(), bits: 16, users_at_peak: q.users,
    input_tokens: p.input, output_tokens: p.output, context_tokens: Math.max(4000, p.input + p.output),
    ms_per_token: p.ms * f, first_token_s: p.first * f,
    budget_per_month: q.budget === '' ? null : Number(q.budget), start: new Date().toISOString(), periods: q.periods,
  }
}

/** Suggestions only; any name can be typed. The server decides which it knows, and asks for the size of one it does not. */
export const MODELS = ['Llama 3.1 8B', 'Llama 3.3 70B', 'Mistral 7B', 'Qwen 2.5 32B', 'Qwen 2.5 72B']
