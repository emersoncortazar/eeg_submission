// Receives pasted text and returns the workload form as JSON (plan section 6.9).
// The language model key stays here and never reaches the browser.
// Not connected yet: the team has not chosen a provider. Until then this returns an
// error and the web app shows the five questions, which give the same result.
export default async (req: Request) => {
  if (req.method !== 'POST') return json({ error: 'Send the text with POST.' }, 405)
  const { text } = await req.json().catch(() => ({ text: null }))
  if (typeof text !== 'string' || !text.trim()) return json({ error: 'There was no text to read.' }, 400)
  if (!process.env.LLM_API_KEY) {
    return json({ error: 'Reading pasted text is not set up yet. Answer the five questions instead.', code: 'llm_off' }, 503)
  }
  // TODO(E12): call the chosen provider with the prompt in the plan, section 6.9, and return its JSON.
  return json({ error: 'Reading pasted text is not set up yet. Answer the five questions instead.', code: 'llm_off' }, 503)
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
