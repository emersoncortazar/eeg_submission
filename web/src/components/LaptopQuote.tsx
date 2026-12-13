import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, laptopPreview } from '../api'
import { chipName } from '../format'
import { compareRates, dollars, durationCost } from '../laptop'
import type { LaptopPreview, LaptopRequest, LaptopTerms } from '../types'
import { W } from '../words'
import { useAtDesk } from './Layout'

const R = W.rent
type Match = NonNullable<LaptopPreview['best']>
type Check = { key: string; data?: LaptopPreview; error?: string; last?: Match; changedFrom?: Match }
type Comparison = NonNullable<ReturnType<typeof compareRates>>

// One request in flight at a time. A late response for a different task can't enable Rent.
export function useOffer(need: LaptopRequest | null, refresh: number) {
  const [check, setCheck] = useState<Check>()
  const key = need ? JSON.stringify(need) + '/' + refresh : ''
  useEffect(() => {
    if (!need) { setCheck(undefined); return }
    let live = true, timer: number
    const poll = async () => {
      try {
        const data = await laptopPreview(need)
        if (!live) return
        setCheck(prev => {
          const prior = prev?.key === key ? prev : undefined
          const old = prior?.last
          const changed = old && data.best && old.quote.revision !== data.best.quote.revision
          return { key, data, last: data.best ?? old, changedFrom: changed ? old : prior?.changedFrom }
        })
      } catch (err) {
        if (!live) return
        const old = err instanceof ApiError && ['not_found', 'http_404', 'http_405'].includes(err.code)
        const error = old ? R.oldServer : err instanceof Error ? err.message : W.errors.generic
        setCheck(prev => prev?.key === key ? { ...prev, data: undefined, error } : { key, error })
      }
      if (live) timer = window.setTimeout(poll, 4000)
    }
    void poll()
    return () => { live = false; window.clearTimeout(timer) }
  }, [key, need])
  const current = check?.key === key ? check : undefined
  // Approval applies only to the quote that was visible when the button was pressed.
  const accept = () => setCheck(prev => prev === current && prev ? { ...prev, changedFrom: undefined } : prev)
  return { ...current, review: !!current?.changedFrom, accept }
}

export function RateComparison({ comparison, terms }: { comparison: Comparison; terms: LaptopTerms }) {
  const { rows, available, seconds } = comparison
  if (rows.length < 2) return null
  return (
    <div className="rate-comparison">
      <h3>{R.compareTitle}</h3>
      {available > rows.length && <p className="muted">{R.shown} {rows.length} {R.of} {available} {R.eligible}</p>}
      <table aria-label={R.compareTitle}>
        <thead><tr>
          <th scope="col">{R.laptop}</th><th scope="col">{R.priceColumn}</th>
          <th scope="col">{terms.kind === 'train' ? seconds + ' s' : terms.minutes + ' ' + R.minutes} {R.estimate}</th>
        </tr></thead>
        <tbody>{rows.map((row, i) => (
          <tr key={i}>
            <th scope="row"><span>{row.name}</span>{row.model_id && <small>{row.model_id}</small>}</th>
            <td>{dollars(row.price_per_hour)}</td>
            <td>{durationCost(row.price_per_hour, seconds)}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}

export function SessionCost({ terms, held, savings }: {
  terms: LaptopTerms; held?: number; savings?: Comparison['savings']
}) {
  const { price_per_hour: rate, minutes } = terms
  const seconds = held ?? minutes * 60
  return (
    <div className="laptop-cost">
      <div><b>{dollars(rate)}</b> {R.perHour} <span className="tag">{R.rate}</span></div>
      {savings && <p className="rate-savings">{dollars(savings.amount)} ({savings.percent}) {R.saved} {savings.name}</p>}
      {terms.seconds && held === undefined && <p className="cost-line training-cost">
        <span>{R.trainingOnly} · {terms.seconds} s</span><strong>{durationCost(rate, terms.seconds)}</strong>
      </p>}
      <p className="cost-line">
        <span>{held === undefined ? R.session : R.elapsed} · {held === undefined ? minutes + ' ' + R.minutes : seconds + ' s'} <small className="tag">{W.sell.cost.calculated}</small></span>
        <strong>{durationCost(rate, seconds)}</strong>
      </p>
      <details><summary>{R.math}</summary>
        <p>{dollars(rate)} × {seconds} s ÷ 3,600 s = {durationCost(rate, seconds)}</p>
        {terms.seconds && held === undefined && <p>{dollars(rate)} × {terms.seconds} s ÷ 3,600 s = {durationCost(rate, terms.seconds)}</p>}
        {savings && <p>({dollars(savings.reference)} − {dollars(rate)}) ÷ {dollars(savings.reference)} × 100% ≈ {savings.percent}</p>}
        <p>{R.hold}</p>
      </details>
    </div>
  )
}

function Availability({ data }: { data: LaptopPreview }) {
  const { counts } = data
  const reasons = (Object.keys(R.counts) as (keyof typeof R.counts)[]).filter(k => counts[k])
  if (!reasons.length) return null
  return (
    <details className="availability">
      <summary>{R.checks}</summary>
      {reasons.map(k => <div className="laptop-row" key={k}><span>{R.counts[k]}</span><b>{counts[k]}</b></div>)}
      <p className="muted">{R.compare}</p>
      <p className="muted">{R.how}</p>
    </details>
  )
}

const trainingRequest: LaptopRequest = { kind: 'train', seconds: 10 }

// Only mounted when text has no match. Always preview again before enabling a rental.
function TrainingPreview({ onPreview }: { onPreview: () => void }) {
  const alternative = useOffer(trainingRequest, 0)
  if (!alternative.data?.best) return null
  return (
    <div className="training-preview">
      <p>{R.previewNote}</p>
      <button type="button" onClick={onPreview}>{R.trainingPreview}</button>
    </div>
  )
}

export function LaptopQuote({ check, comparison, swap, onSwap, retry, onPreview }: {
  check: ReturnType<typeof useOffer>; comparison: Comparison | null
  swap: boolean; onSwap: (value: boolean) => void; retry: () => void; onPreview?: () => void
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
              <p className="laptop-why">{comparison?.available === 1 ? R.only : comparison?.tied ? R.tie : R.lowest}</p>
            </>
          ) : (
            <><p className="laptop-name">{R.noFit}</p><p>{help}</p>
              {help !== R.busy && <p className="muted">{R.waiting}</p>}
              {onPreview && (c?.untested || c?.unpriced || c?.slow || c?.loaded) ? <TrainingPreview onPreview={onPreview} /> : null}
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
          <SessionCost terms={best.quote} savings={comparison?.savings} />
          <p className="muted">{R.holdNote} {R.autoReturn} {data.idle_seconds / 60} {R.minutes} {R.idle} {R.demo}</p>
          <label className="check">
            <input type="checkbox" checked={swap} onChange={e => onSwap(e.target.checked)} />
            <span>{R.switch}{best.model_id && <small>{R.same}</small>}</span>
          </label>
          {check.changedFrom && <div className="note price-review" role="alert">
            <strong>{R.changed}</strong>
            <p>{R.previous} · {check.changedFrom.name} · {dollars(check.changedFrom.quote.price_per_hour)} {R.perHour}</p>
            <p>{R.current} · {best.name} · {dollars(best.quote.price_per_hour)} {R.perHour}</p>
            <button type="button" onClick={check.accept}>{R.review}</button>
          </div>}
        </>
      )}
      {data && <Availability data={data} />}
    </div>
  )
}
