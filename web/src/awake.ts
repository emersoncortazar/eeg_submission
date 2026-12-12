// Keeps a joined laptop working: a steady clock and a screen that does not sleep.

/** Calls fn every ms. The clock runs in a small worker, because a browser slows a page's own timers when its tab is behind another. */
export function steady(fn: () => void, ms: number): () => void {
  try {
    const url = URL.createObjectURL(new Blob([`setInterval(() => postMessage(0), ${ms})`], { type: 'text/javascript' }))
    const w = new Worker(url)
    w.onmessage = fn
    return () => { w.terminate(); URL.revokeObjectURL(url) }
  } catch {
    const t = setInterval(fn, ms)
    return () => clearInterval(t)
  }
}

/** Lets the page breathe between slices of work. Unlike setTimeout, this is not slowed when the tab is behind another. */
export const breathe = () => new Promise<void>(done => {
  const c = new MessageChannel()
  c.port1.onmessage = () => { c.port1.close(); done() }
  c.port2.postMessage(0)
})

type Lock = { release(): Promise<void> }
/** Asks the browser to keep the screen on while this tab is in front. Asks again each time the tab comes back. */
export function screenOn(): () => void {
  const api = (navigator as Navigator & { wakeLock?: { request(kind: 'screen'): Promise<Lock> } }).wakeLock
  let lock: Lock | null = null, over = false
  const ask = () => {
    if (!api || over || document.visibilityState !== 'visible') return
    api.request('screen').then(l => { if (over) void l.release().catch(() => {}); else lock = l }, () => {})
  }
  ask()
  document.addEventListener('visibilitychange', ask)
  return () => { over = true; document.removeEventListener('visibilitychange', ask); void lock?.release().catch(() => {}) }
}
