/** A browser can block session storage. Keep the current page usable until reload. */
export function tabValue(key: string) {
  let fallback: string | null | undefined
  return {
    read() {
      if (fallback !== undefined) return fallback
      try { return sessionStorage.getItem(key) } catch { return null }
    },
    write(next: string | null) {
      try {
        if (next === null) sessionStorage.removeItem(key)
        else sessionStorage.setItem(key, next)
        fallback = undefined
      } catch { fallback = next }
    },
  }
}
