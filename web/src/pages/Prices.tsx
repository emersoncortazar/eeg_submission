// What each GPU costs on Lightning, and its official specs. Other clouds are left out: this screen is for selling Lightning's own.
// A GPU with no Lightning price is left out too.
import { useEffect, useState } from 'react'
import { ApiError, chips as listChips, prices as listPrices, refreshPrices } from '../api'
import { useAtDesk } from '../components/Layout'
import { ago, money } from '../format'
import type { Chip, PriceRow, Prices as PricesData, SpecRow } from '../types'
import { useLoad } from '../useLoad'
import { W } from '../words'

const P = W.prices
const FIELDS = ['memory_gb', 'mem_bandwidth_gbps', 'compute_tflops'] as const
const HOME = 'Lightning'

const when = (iso: string) => {
  const ms = Date.now() - new Date(iso).getTime()
  return ms < 36e5 ? ago(ms) : new Date(iso).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
}

/** A number that opens its source. The time it was read is under it. */
function Sourced({ text, row }: { text: string; row: PriceRow | SpecRow }) {
  return <><a href={row.source_url} target="_blank" rel="noreferrer">{text}</a><br /><span className="muted small">{when(row.read_at)}{row.note && <><br />{row.note}</>}</span></>
}

export function Prices({ inside = false }: { inside?: boolean }) {
  const atDesk = useAtDesk()
  const [tick, setTick] = useState(0)
  const table = useLoad(listChips, [])
  // The reading of pages may not be on this server yet. Then the list we typed in is shown, and it says so.
  const live = useLoad<PricesData | null>(() => listPrices().catch(e => { if (e instanceof ApiError && e.code === 'not_found') return null; throw e }), [tick], 15000)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const refreshing = busy || live.data?.refreshing === true

  // Keep the saved table visible. Poll more often only while a refresh is running.
  useEffect(() => {
    if (!live.data?.refreshing) return
    const timer = window.setTimeout(() => setTick(t => t + 1), 1000)
    return () => window.clearTimeout(timer)
  }, [live.data])

  async function check() {
    setBusy(true); setProblem(null)
    try {
      const got = await refreshPrices()
      // A 202 must keep the button disabled even if the first status request is slow.
      live.setData(got)
      setTick(t => t + 1)
    }
    catch (e) { setProblem(e instanceof Error ? e.message : W.errors.generic) }
    finally { setBusy(false) }
  }

  const rows = (live.data?.prices ?? []).filter(r => r.provider === HOME), specs = live.data?.specs ?? []
  const lastSpec = specs.reduce((last, s) => s.read_at > last ? s.read_at : last, '')
  const list: Chip[] = (table.data?.chips ?? []).filter(c => c.price_per_hour !== null || rows.some(r => r.gpu === c.id))
  const providers = [HOME]
  const price = (gpu: string, provider: string) => rows.find(r => r.gpu === gpu && r.provider === provider)
  const spec = (gpu: string, field: string) => specs.find(s => s.gpu === gpu && s.field === field)
  const lowest = (gpu: string) => Math.min(...rows.filter(r => r.gpu === gpu).map(r => r.price_per_hour))

  const specCell = (c: Chip, field: typeof FIELDS[number]) => {
    const s = spec(c.id, field)
    if (s) return <Sourced row={s} text={`${s.value.toLocaleString('en-US')} ${P.units[field]}`} />
    const typed = c[field]
    return typed === null ? <span className="muted">{P.blank}</span> : <>{typed.toLocaleString('en-US')} {P.units[field]}<br /><span className="muted small">{P.typed}</span></>
  }
  const priceCell = (c: Chip, provider: string) => {
    const r = price(c.id, provider)
    if (r) return <span className={rows.filter(x => x.gpu === c.id).length > 1 && r.price_per_hour === lowest(c.id) ? 'lowest' : undefined}><Sourced row={r} text={money(r.price_per_hour, true)} /></span>
    if (provider === HOME && c.price_per_hour !== null) return <><a href="https://lightning.ai/pricing" target="_blank" rel="noreferrer">{money(c.price_per_hour, true)}</a><br /><span className="muted small">{P.typed}</span></>
    return <span className="muted">{provider === HOME ? P.onRequest : P.notListed}</span>
  }
  const error = problem ?? table.error ?? live.error ?? (!refreshing && live.data?.problems?.join(' '))
  return (
    <>
      {inside ? <h2 className="big">{P.title}</h2> : <h1>{P.title}</h1>}
      <p className="muted">{P.what}</p>
      <p className="row">
        <span className="muted" role="status">{refreshing ? P.checking : lastSpec ? `${P.lastRead} ${when(lastSpec)}` : P.notYet}</span>
        {atDesk && live.data && <button className="primary right" disabled={refreshing} onClick={() => void check()}>{P.check}</button>}
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      {!table.data && !table.error && <p className="muted">{W.loading}</p>}
      {list.length > 0 && (
        <div className="scroll"><table className="prices">
          <thead>
            <tr><th rowSpan={2}>{P.gpu}</th><th colSpan={providers.length}>{P.perHour}</th><th colSpan={FIELDS.length}>{P.specs}</th></tr>
            <tr>{providers.map(p => <th key={p}>{p}</th>)}{FIELDS.map(f => <th key={f}>{P.fields[f]}</th>)}</tr>
          </thead>
          <tbody>{list.map(c => (
            <tr key={c.id}><td><b>{c.name}</b></td>
              {providers.map(p => <td key={p}>{priceCell(c, p)}</td>)}
              {FIELDS.map(f => <td key={f}>{specCell(c, f)}</td>)}</tr>
          ))}</tbody>
        </table></div>
      )}
      <p className="muted">{P.note}{specs.length > 0 && ` ${P.credit}`}</p>
    </>
  )
}
