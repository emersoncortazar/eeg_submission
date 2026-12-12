// The join link, and the one line that runs the agent outside the browser.
const AGENT = 'https://raw.githubusercontent.com/emersoncortazar/eeg_submission/scaffold/first-hour/tools/agent.py'

/** Without a code when the server does not ask for one. */
export const joinLink = (origin: string, code: string) => `${origin}/join${code ? `?code=${encodeURIComponent(code)}` : ''}`

/** True when this page comes from the site, which carries the short lines at /w and /m (see vite.config.ts). */
export const hasShortLine = Boolean(import.meta.env.VITE_API_URL)

/** The line to paste. A page served by the server itself has no such files, so it gives the long form,
 *  which needs Python and Ollama already there. */
export function joinCommand(server: string, code: string, name: string, windows: boolean): string {
  if (hasShortLine) return windows ? `irm ${window.location.origin}/w | iex` : `curl -sL ${window.location.origin}/m | sh`
  const args = `--server ${server}${code ? ` --code ${code}` : ''} --name "${name.replace(/"/g, '')}"`
  return windows ? `irm ${AGENT} | python - ${args}` : `curl -fsSL ${AGENT} | python3 - ${args}`
}
