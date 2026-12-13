// What each GPU costs on Lightning, and its official specs. Other clouds are left out: this screen is for selling Lightning's own.
// A GPU with no Lightning price is left out too.
import { useEffect, useState } from 'react'
import { ApiError, chips as listChips, prices as listPrices, refreshPrices } from '../api'
import { useAtDesk } from '../components/Layout'
import { ago, money } from '../format'
import type { Chip, Prices as PricesData, SpecRow } from '../types'
import { useLoad } from '../useLoad'
import { W } from '../words'

const P = W.prices
const FIELDS = ['memory_gb', 'mem_bandwidth_gbps', 'compute_tflops'] as const

const when = (iso: string) => {
  const ms = Date.now() - new Date(iso).getTime()
  return ms < 36e5 ? ago(ms) : new Date(iso).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
}

/** A number that opens its source. The time it was read is under it. */
function Sourced({ text, row }: { text: string; row: SpecRow }) {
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

  const specs = live.data?.specs ?? []
  const lastSpec = specs.reduce((last, s) => s.read_at > last ? s.read_at : last, '')
  const list = (table.data?.chips ?? []).filter(c => !c.added_by_user && c.price_per_hour !== null)

  // Match the same GPU variant as the estimator. A secondary source can fill a gap, never replace a cited spec.
  const specCell = (c: Chip, field: typeof FIELDS[number]) => {
    const typed = c[field]
    const text = typed === null ? P.blank : `${typed.toLocaleString('en-US')} ${P.units[field]}`
    if (typed !== null && c.source_url) return <a href={c.source_url} target="_blank" rel="noreferrer">{text}</a>
    const s = specs.find(s => s.gpu === c.id && s.field === field)
    if (s) return <Sourced row={s} text={`${s.value.toLocaleString('en-US')} ${P.units[field]}`} />
    return <span className="muted">{text}</span>
  }
  const priceCell = (c: Chip) => {
    if (c.price_per_hour === null) return <span className="muted">{P.onRequest}</span>
    const rate = money(c.price_per_hour, true)
    // Older servers don't return separate price sources. The 80 GB version was checked in Studio.
    const url = c.price_source_url === undefined && c.id !== 'A100-80' ? 'https://lightning.ai/pricing' : c.price_source_url
    return url ? <a href={url} target="_blank" rel="noreferrer">{rate}</a>
      : <>{rate}<span className="small muted">{c.price_note ?? P.studio}</span></>
  }
  const error = problem ?? table.error
  const warning = live.error ?? (!refreshing && live.data?.problems?.join(' '))
  return (
    <>
      {inside ? <h2 className="big">{P.title}</h2> : <h1>{P.title}</h1>}
      <p className="muted">{P.what}{atDesk && live.data && ` ${P.refreshHint}`}</p>
      <p className="row">
        <span className="muted" role="status">{refreshing ? P.checking : lastSpec ? `${P.lastRead} ${when(lastSpec)}` : P.notYet}</span>
        {atDesk && live.data && <button className="primary right" disabled={refreshing} onClick={() => void check()}>{P.check}</button>}
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      {warning && <p className="note">{list.length > 0 && P.saved} <span role={atDesk ? 'alert' : 'status'}>{warning}</span></p>}
      {!table.data && !table.error && <p className="muted">{W.loading}</p>}
      {table.data && !list.length && !error && <p className="muted">{P.empty}</p>}
      {list.length > 0 && (
        <div className="scroll price-list" role="region" aria-label={P.title} tabIndex={0}><table className="prices">
          <thead>
            <tr><th scope="col">{P.gpu}</th><th scope="col">{P.perHour}</th>
              {FIELDS.map(f => <th scope="col" key={f}>{P.fields[f]}</th>)}</tr>
          </thead>
          <tbody>{list.map(c => (
            <tr key={c.id}>
              <th scope="row">{c.name}{c.id === 'B200' && <span className="small muted">{P.eightOnly}</span>}
                {c.date_read && <span className="small muted">{P.checked} <time dateTime={c.date_read}>{c.date_read}</time></span>}</th>
              <td>{priceCell(c)}</td>
              {FIELDS.map(f => <td key={f}>{specCell(c, f)}</td>)}</tr>
          ))}</tbody>
        </table></div>
      )}
      <p className="muted">{P.note}{specs.length > 0 && ` ${P.credit}`}</p>
    </>
  )
}
