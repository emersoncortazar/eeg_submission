// Serving a small model inside a browser tab, with WebLLM on the laptop's graphics chip (WebGPU).
// Nothing is installed: the model is downloaded into the browser's own storage, once.
// The model is fixed here. The server can only ask this tab to answer with it, never to load anything else.
export const BROWSER_MODEL = 'qwen2.5:0.5b'           // the name the server knows it by; also on the agent's list
export const BROWSER_MODEL_NOTE = 'Qwen2.5 0.5B, 4-bit, served in the browser by WebLLM on WebGPU'
export const DOWNLOAD_MB = 300                        // rough size of the one download

type Engine = {
  chat: { completions: { create(req: Record<string, unknown>): Promise<{
    choices: { message: { content: string | null } }[]
    usage?: { prompt_tokens: number; completion_tokens: number
      extra: { e2e_latency_s: number; decode_tokens_per_s: number; time_to_first_token_s: number; time_per_output_token_s: number } }
  }> } }
  resetChat?: () => Promise<void>
  unload(): Promise<void>
}
export type Answer = {
  text: string; input_tokens: number; output_tokens: number
  ms_per_token: number; first_token_s: number; tokens_per_s: number; requests_per_s: number
}

let engine: Engine | null = null

type Gpu = { requestAdapter(): Promise<{ features: Set<string> } | null> }
const gpu = () => (navigator as Navigator & { gpu?: Gpu }).gpu

/** Null when this browser can run a model; otherwise the reason it cannot, in plain words. */
export async function cannotServe(): Promise<string | null> {
  if (!gpu()) return 'This browser cannot use the graphics chip for this (no WebGPU). Try Chrome or Edge.'
  const adapter = await gpu()!.requestAdapter().catch(() => null)
  return adapter ? null : 'This browser could not reach the graphics chip.'
}

export async function loadModel(onProgress: (fraction: number, text: string) => void): Promise<void> {
  if (engine) return
  const adapter = await gpu()!.requestAdapter()
  const id = adapter?.features.has('shader-f16') ? 'Qwen2.5-0.5B-Instruct-q4f16_1-MLC' : 'Qwen2.5-0.5B-Instruct-q4f32_1-MLC'
  const { CreateWebWorkerMLCEngine } = await import('@mlc-ai/web-llm')      // loaded only when someone asks for it
  const worker = new Worker(new URL('./modelWorker.ts', import.meta.url), { type: 'module' })
  engine = await CreateWebWorkerMLCEngine(worker, id, { initProgressCallback: r => onProgress(r.progress, r.text) }) as unknown as Engine
}

export const isLoaded = () => engine !== null

/** One request, one answer. No conversation is kept between calls. */
export async function generate(prompt: string, maxTokens: number): Promise<Answer> {
  if (!engine) throw new Error('No model is loaded.')
  await engine.resetChat?.()
  const r = await engine.chat.completions.create({ messages: [{ role: 'user', content: prompt }], max_tokens: maxTokens })
  const u = r.usage
  if (!u || !u.completion_tokens) throw new Error('No timing came back.')
  return {
    text: r.choices[0]?.message.content ?? '', input_tokens: u.prompt_tokens, output_tokens: u.completion_tokens,
    ms_per_token: u.extra.time_per_output_token_s * 1000, first_token_s: u.extra.time_to_first_token_s,
    tokens_per_s: u.extra.decode_tokens_per_s, requests_per_s: u.extra.e2e_latency_s > 0 ? 1 / u.extra.e2e_latency_s : 0,
  }
}

export async function unloadModel(): Promise<void> {
  const e = engine
  engine = null
  await e?.unload().catch(() => {})
}

const median = (xs: number[]) => { const s = [...xs].sort((a, b) => a - b); return s[Math.floor(s.length / 2)] }
const TEXT = 'A warehouse receives goods from suppliers, stores them on shelves, and sends them out when customers order. Staff record every arrival and every departure so the count stays correct. '
const SIZES: [string, string, number][] = [
  ['short', 'Reply with one short sentence about the weather.', 32],
  ['long', TEXT.repeat(20) + '\nSummarize the text above in a few sentences.', 128],
]

/** The same speed test the agent runs: a warm-up, then three requests at each of two sizes; the median of each. */
export async function speedTest(report: (row: Record<string, unknown>) => Promise<unknown>, say: (line: string) => void): Promise<number> {
  await generate('Say hello.', 8)
  let sent = 0
  for (const [label, prompt, max] of SIZES) {
    const runs: Answer[] = []
    for (let i = 0; i < 3; i++) runs.push(await generate(`Request ${i + 1}.\n${prompt}`, max))
    const mid = (k: keyof Omit<Answer, 'text'>) => median(runs.map(r => r[k]))
    await report({
      model_id: BROWSER_MODEL, input_tokens: Math.round(mid('input_tokens')), output_tokens: Math.round(mid('output_tokens')), batch: 1,
      ms_per_token: +mid('ms_per_token').toFixed(2), first_token_s: +mid('first_token_s').toFixed(3),
      requests_per_s: +mid('requests_per_s').toFixed(4), source: 'measured',
      source_note: `browser self-test, ${label} request, median of 3. ${BROWSER_MODEL_NOTE}`,
    })
    sent++
    say(`${label}: ${mid('tokens_per_s').toFixed(1)} tokens a second`)
  }
  return sent
}
