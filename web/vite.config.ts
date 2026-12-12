import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ command, mode }) => {
  // Stubs are for development only. A build that would ship them fails here.
  const env = { ...loadEnv(mode, process.cwd(), 'VITE_'), ...process.env }
  if (command === 'build' && env.VITE_USE_STUBS === 'true') {
    throw new Error('VITE_USE_STUBS is true. Stub responses must never be built or deployed. Set it to false.')
  }
  return { plugins: [react()] }
})
