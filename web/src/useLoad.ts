import { useCallback, useEffect, useState } from 'react'

/** Loads once, and again every `everyMs` if given. Keeps the last good data on a failed refresh. */
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[], everyMs?: number) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [at, setAt] = useState<number | null>(null)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = useCallback(fn, deps)
  useEffect(() => {
    let live = true
    const run = () => load().then(
      d => { if (live) { setData(d); setError(null); setAt(Date.now()) } },
      e => { if (live) setError(e instanceof Error ? e.message : String(e)) })
    run()
    const timer = everyMs ? setInterval(run, everyMs) : undefined
    return () => { live = false; if (timer) clearInterval(timer) }
  }, [load, everyMs])
  return { data, error, at, setData }
}
