// The join link and the one command that makes a machine able to run real jobs.
const AGENT = 'https://raw.githubusercontent.com/emersoncortazar/eeg_submission/scaffold/first-hour/tools/agent.py'

export const joinLink = (origin: string, code: string) => `${origin}/join?code=${encodeURIComponent(code)}`

/** Fetches the agent (one readable file) and runs it. Needs Python; the model work needs Ollama. */
export function joinCommand(server: string, code: string, name: string, windows: boolean): string {
  const args = `--server ${server} --code ${code} --name "${name.replace(/"/g, '')}"`
  return windows ? `irm ${AGENT} | python - ${args}` : `curl -fsSL ${AGENT} | python3 - ${args}`
}
