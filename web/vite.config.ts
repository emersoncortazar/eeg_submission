import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import { readFileSync } from 'node:fs'

/** Puts the one-line join on the site: /w for Windows, /m for Mac and Linux, and the agent they run. Only when a server address is built in. */
const oneLineJoin = (server: string) => ({
  name: 'one-line-join',
  generateBundle(this: { emitFile(f: { type: 'asset'; fileName: string; source: string }): void }) {
    if (!server) return
    const read = (f: string) => readFileSync(`../tools/${f}`, 'utf8').replace(/\r\n/g, '\n')
    const put = (fileName: string, source: string) => this.emitFile({ type: 'asset', fileName, source })
    put('w', read('join.ps1').replace('__SERVER__', server))
    put('m', read('join.sh').replace('__SERVER__', server))
    put('agent.py', read('agent.py'))
    put('_headers', ['/w', '/m', '/agent.py'].map(p => `${p}\n  Content-Type: text/plain; charset=utf-8\n  Cache-Control: no-cache\n`).join(''))
  },
})

export default defineConfig(({ command, mode }) => {
  // Stubs are for development only. A build that would ship them fails here.
  const env = { ...loadEnv(mode, process.cwd(), 'VITE_'), ...process.env }
  if (command === 'build' && env.VITE_USE_STUBS === 'true') {
    throw new Error('VITE_USE_STUBS is true. Stub responses must never be built or deployed. Set it to false.')
  }
  return { plugins: [react(), oneLineJoin((env.VITE_API_URL ?? '').replace(/\/$/, ''))] }
})
