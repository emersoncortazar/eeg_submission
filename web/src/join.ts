// The join link, and the one line that runs the agent outside the browser.
const AGENT = 'https://raw.githubusercontent.com/emersoncortazar/eeg_submission/scaffold/first-hour/tools/agent.py'

export const joinLink = (origin: string, code: string) => `${origin}/join?code=${encodeURIComponent(code)}`

/** The line to paste. On the site it is short, and asks for permission, a name and the join code (see vite.config.ts).
 *  A page served by the server itself has no such files, so it gives the long form, which needs Python and Ollama already there. */
export function joinCommand(server: string, code: string, name: string, windows: boolean): string {
  if (import.meta.env.VITE_API_URL) return windows ? `irm ${window.location.origin}/w | iex` : `curl -sL ${window.location.origin}/m | sh`
  const args = `--server ${server} --code ${code} --name "${name.replace(/"/g, '')}"`
  return windows ? `irm ${AGENT} | python - ${args}` : `curl -fsSL ${AGENT} | python3 - ${args}`
}
