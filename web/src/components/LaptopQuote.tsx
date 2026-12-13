import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, laptopPreview } from '../api'
import { chipName } from '../format'
import { dollars, durationCost } from '../laptop'
import type { LaptopPreview, LaptopRequest, LaptopTerms } from '../types'
import { W } from '../words'
import { useAtDesk } from './Layout'

const R = W.rent
type Check = { key: string; data?: LaptopPreview; error?: string; changed?: boolean }

// One request in flight at a time. A late response for a different task can't enable Rent.
export function useOffer(need: LaptopRequest | null, refresh: number) {
  const [check, setCheck] = useState<Check>()
  const [accepted, accept] = useState('')
  const key = need ? JSON.stringify(need) + '/' + refresh : ''
  useEffect(() => {
    if (!need) return
    let live = true, timer: number
    let previous = '', changed = false
    const poll = async () => {
      try {
        const data = await laptopPreview(need)
        if (!live) return
        const revision = data.best?.quote.revision
        if (revision) {
          if (previous && previous !== revision) changed = true
          previous = revision
        }
        setCheck({ key, data, changed })
      } catch (err) {
        if (!live) return
        const old = err instanceof ApiError && ['not_found', 'http_404', 'http_405'].includes(err.code)
        setCheck({ key, error: old ? R.oldServer : err instanceof Error ? err.message : W.errors.generic })
      }
      if (live) timer = window.setTimeout(poll, 4000)
    }
    void poll()
    return () => { live = false; window.clearTimeout(timer) }
  }, [key, need])
  const current = check?.key === key ? check : undefined
  const id = key + current?.data?.best?.quote.revision
  return { ...current, review: current?.changed && id !== accepted, accept: () => accept(id) }
}

export function SessionCost({ terms, held }: { terms: LaptopTerms; held?: number }) {
  const { price_per_hour: rate, minutes } = terms
  const seconds = held ?? minutes * 60
  return (
    <div className="laptop-cost">
      <div><b>{dollars(rate)}</b> {R.perHour} <span className="tag">{R.rate}</span></div>
      <p>{held === undefined ? R.session : R.elapsed} · {held === undefined ? minutes + ' ' + R.minutes : seconds + ' s'}
        {' '}<strong>{durationCost(rate, seconds)}</strong> <span className="tag">{W.sell.cost.calculated}</span></p>
      {terms.seconds && held === undefined && <p>{R.trainingOnly} · {terms.seconds} s <strong>{durationCost(rate, terms.seconds)}</strong></p>}
      <details><summary>{R.math}</summary>
        <p>{dollars(rate)} × {seconds} s ÷ 3,600 s = {durationCost(rate, seconds)}</p>
        {terms.seconds && held === undefined && <p>{dollars(rate)} × {terms.seconds} s ÷ 3,600 s = {durationCost(rate, terms.seconds)}</p>}
        <p>{R.hold}</p>
      </details>
    </div>
  )
}

function Availability({ data }: { data: LaptopPreview }) {
  const { counts, alternatives } = data
  const reasons = (Object.keys(R.counts) as (keyof typeof R.counts)[]).filter(k => counts[k])
  if (!reasons.length) return null
  return (
    <details className="availability">
      <summary>{alternatives.length ? R.options : R.checks}</summary>
      {alternatives.map(a => <div className="laptop-row" key={a.name}>
        <span>{a.name}{a.model_id && <small> · {a.model_id}</small>}</span>
        <strong>{dollars(a.price_per_hour)} {R.perHour}</strong>
      </div>)}
      {reasons.map(k => <div className="laptop-row" key={k}><span>{R.counts[k]}</span><b>{counts[k]}</b></div>)}
      <p className="muted">{R.compare}</p>
      <p className="muted">{R.how}</p>
    </details>
  )
}

export function LaptopQuote({ check, swap, onSwap, retry }: {
  check: ReturnType<typeof useOffer>; swap: boolean; onSwap: (value: boolean) => void; retry: () => void
}) {
  const desk = useAtDesk()
  const { data, error } = check
  const best = data?.best, c = data?.counts
  const needsTest = !!c?.untested && !data?.models.length
  const help = needsTest ? R.needTests : c?.unpriced ? R.unpriced : c?.slow ? R.slow : c?.untested ? R.noTest : c?.busy || c?.loaded ? R.busy : R.noMachines
  return (
    <div className="laptop-pick">
      <div className="laptop-row"><h3>{R.pick}</h3>{best && <span className="laptop-ready">{R.ready}</span>}</div>
      <div role="status">
        {error ? <><p className="error">{error}</p><button type="button" onClick={retry}>{R.retry}</button></> :
          !data ? <p>{R.checking}</p> : best ? (
            <>
              <p className="laptop-name">{best.name}</p>
              {best.chip && <p className="muted">{chipName(best.chip)}</p>}
              <p className="muted">{best.model_id ?? R.trainingJob}
                {best.tokens_per_s !== null && best.test && <> · {best.tokens_per_s} {W.now.tokens} <span className="tag">{R.test[best.test]}</span></>}</p>
              <p className="laptop-why">{R.lowest}</p>
            </>
          ) : (
            <><p className="laptop-name">{R.noFit}</p><p>{help}</p>
              {help !== R.busy && <p className="muted">{R.waiting}</p>}
              <div className="row">
                {desk && (!!c?.unpriced || !!c?.untested) &&
                  <Link to="/desk?tab=machines">{c?.untested ? R.setup : R.rates}</Link>}
                <Link to="/#add" onClick={() => document.getElementById('add')?.scrollIntoView()}>{R.add}</Link>
              </div>
            </>
          )}
      </div>
      {data && best && (
        <>
          <SessionCost terms={best.quote} />
          <p className="muted">{R.autoReturn} {data.idle_seconds / 60} {R.minutes} {R.idle} {R.demo}</p>
          <label className="check">
            <input type="checkbox" checked={swap} onChange={e => onSwap(e.target.checked)} />
            <span>{R.switch}{best.model_id && <small>{R.same}</small>}</span>
          </label>
          {check.review && <div className="note" role="alert">{R.changed} <button type="button" onClick={check.accept}>{R.review}</button></div>}
        </>
      )}
      {data && <Availability data={data} />}
    </div>
  )
}
