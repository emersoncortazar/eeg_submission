// At the top of the Lightning tab: what the customer needs goes in, and the GPU to sell them comes out, with the reason.
// The answer is all the server's (POST /match, fleet "lightning_list"). It is shown once the server says it can answer (recommend_ready on GET /status).
import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, match, models as listModels, num, readText } from '../api'
import { SLOTS, atOnceFrom, hasModelSize, headcount, missing, read, splitPrecision, unsure } from '../ask'
import type { Need, Slot } from '../ask'
import { gpus, money } from '../format'
import { MONTH_HOURS, quoteMoney, runtimeCost } from '../quote'
import { QuoteCost } from './QuoteCost'
import type { MatchResult, Option } from '../types'
import { useLoad } from '../useLoad'
import { W } from '../words'
import { useStatus } from './Layout'
import { FEEL, PRESETS, toWorkload } from '../workload'
import type { Details } from '../workload'

const R = W.sell, M = W.match, T = W.sell.talk

function Fit({ o }: { o: Option }) {
  return <>{o.gpus.map(g => g.fill_pct !== undefined && (
    <label className="meter" key={g.chip}><span>{R.memoryUsed}{o.gpus.length > 1 && `, ${g.chip}`}<b>{g.fill_pct}%</b></span><progress value={g.fill_pct} max={100} /></label>
  ))}</>
}

function Math_({ lines }: { lines: string[] }) {
  return lines.length === 0 ? null : <details><summary>{M.math}</summary><ul>{[...new Set(lines)].map(x => <li key={x}>{x}</li>)}</ul></details>
}

type Line = { from: 'us' | 'them'; text: string }
const FIRST: Line[] = [{ from: 'us', text: T.hello }]
const badBudget = (v: string) => v !== '' && (!/^\d+(?:\.\d{0,2})?$/.test(v) || !Number.isFinite(Number(v)))
const PEOPLE = [10, 50, 200, 1000]
const FEELS = ['relaxed', 'normal', 'fast']
// The people scale runs from 1 to 100,000 in even steps of size, not of count: stop 0 is 1, stop 40 is 100, stop 100 is 100,000.
const fromStop = (stop: number) => { const n = 10 ** (stop / 20), unit = 10 ** Math.max(0, Math.floor(Math.log10(n)) - 1); return Math.max(1, Math.round(n / unit) * unit) }
const toStop = (people: number) => Math.min(120, Math.max(0, Math.round(20 * Math.log10(people))))
const EACH = [1, 2, 3, 5, 10, 20, 50]
const PEOPLE_DAY = [100, 1000, 10000, 100000]
const READING_WORDS_A_SECOND = 4      // about 240 words a minute
// The stops of the detail scales, in tokens. On screen they are words: a token is about three quarters of a word.
const READS = [100, 250, 500, 1000, 2000, 4000, 8000, 16000, 32000]
const WRITES = [50, 100, 150, 250, 300, 500, 1000, 2000]
const REMEMBERS = [1000, 2000, 4000, 8000, 16000, 32000, 64000, 128000]
const STORED = ['auto', '16', '8', '4']
const nearest = (stops: number[], v: number) => stops.reduce((best, x, i) => Math.abs(x - v) < Math.abs(stops[best] - v) ? i : best, 0)
const inWords = (tokens: number) => { const w = tokens * 0.75, unit = 10 ** Math.max(0, Math.floor(Math.log10(w)) - 1); return (Math.round(w / unit) * unit).toLocaleString() }

export function Recommend() {
  const [need, setNeed] = useState<Need>({})
  const [lines, setLines] = useState<Line[]>(FIRST)
  const [draft, setDraft] = useState('')
  const [among, setAmong] = useState<string[]>([])     // after just "llama": the models it could be
  const [details, setDetails] = useState<Details>({})   // only what the seller moved away from typical
  const [byDay, setByDay] = useState(true)               // people are asked for by the day, unless the seller knows how many at once
  const [daily, setDaily] = useState<number | undefined>(undefined)
  const [each, setEach] = useState(5)                    // messages each person sends a day: an assumption the seller can move
  const [invalidCount, setInvalidCount] = useState('')
  const [budget, setBudget] = useState('')
  const invalidBudget = badBudget(budget)
  const [hours, setHours] = useState(String(MONTH_HOURS))
  const [costs, setCosts] = useState<Record<string, string>>({})   // monthly estimates for each speed
  const [busy, setBusy] = useState(false)
  const [offerEight, setOfferEight] = useState(false)
  const [result, setResult] = useState<MatchResult | null>(null)
  const [retry, setRetry] = useState(0)
  const known = useLoad(() => listModels(), [retry])
  // The two smallest run on our laptops; nobody sizes a data center GPU for them.
  const choices = known.data?.models.filter(m => m.params_billion >= 2) ?? []
  const asking = missing(need)
  const question = !asking ? '' : asking === 'users' && byDay ? T.askDaily
    : asking === 'model_id' && among.length ? T.which : T.ask[asking]
  const st = useStatus()
  const log = useRef<HTMLDivElement>(null)
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight }) }, [lines, busy])

  /** One filled field in plain words, for the list of what is known and for "Understood: ...". */
  const show = (s: Slot, n: Need, inSentence = false): string => {
    if (s === 'kind') return inSentence ? W.kinds[n.kind!].toLowerCase() : W.kinds[n.kind!]
    if (s === 'model_id') return choices.find(m => m.id === n.model_id)?.name ?? n.model_id!
    if (s === 'users') return inSentence ? `${n.users!.toLocaleString()} ${T.people}` : n.users!.toLocaleString()
    return inSentence ? `${W.feel[n.feel!].toLowerCase()} ${T.answers}` : W.feel[n.feel!]
  }

  // A slider is dragged through many values; only the last answer may land on the screen.
  const turn = useRef(0), timer = useRef<number | undefined>(undefined)

  useEffect(() => () => { window.clearTimeout(timer.current); turn.current++ }, [])

  function invalidate() {
    window.clearTimeout(timer.current)
    turn.current++
    setBusy(false)
    setOfferEight(false)
    setResult(null)
    setCosts({})
  }

  async function solve(n: Need, d: Details): Promise<MatchResult> {
    // Compare all speeds at the same precision. Only a seller action can lower it.
    const bits = d.bits ?? 16
    const form = toWorkload({ kind: n.kind!, model_id: n.model_id!, users: n.users!, feel: n.feel!, budget: '', periods: 4 }, bits, d)
    const quote = await match('', { fleet: 'lightning_list', form, start: form.start, periods: form.periods })
    if (quote.form.bits !== bits) throw new Error(T.precisionMismatch)
    return quote
  }

  async function work(n: Need, d: Details = details) {
    invalidate()
    const mine = turn.current
    setBusy(true)
    try {
      const got = await solve(n, d)
      if (mine !== turn.current) return
      setResult(got)
      // The main quote can be used while the other speeds are still loading.
      const month = (r: MatchResult) => {
        const value = r.options.find(o => o.available !== false)?.per_month
        return value == null ? W.prices.onRequest : quoteMoney(value)
      }
      setCosts({ [n.feel!]: month(got) })
      const failure = (e: unknown) => e instanceof ApiError && e.code === 'no_match' ? T.noFit
        : e instanceof ApiError && e.code === 'over_budget' ? T.overBudget : T.compareFailed
      for (const feel of FEELS.filter(f => f !== n.feel)) {
        void solve({ ...n, feel }, d).then(month, failure).then(cost => {
          if (mine === turn.current) setCosts(prev => ({ ...prev, [feel]: cost }))
        })
      }
    }
    catch (err) {
      if (mine !== turn.current) return
      if ((d.bits ?? 16) === 16 && err instanceof ApiError && err.code === 'no_match') {
        if (d.bits === undefined) setOfferEight(true)
        else setLines(l => [...l, { from: 'us', text: T.sixteenOnly }])
      } else {
        setLines(l => [...l, { from: 'us', text: `${T.failed} ${err instanceof Error ? err.message : W.errors.generic}` }])
      }
    }
    finally { if (mine === turn.current) setBusy(false) }
  }

  /** A scale or a list was moved by hand. Once the four main ones are set, the answer follows the hand. */
  function adjust(patch: Need, dPatch: Details = {}, block = invalidBudget) {
    const next = { ...need, ...patch }, d = { ...details, ...dPatch }
    invalidate()
    setNeed(next); setDetails(d); setAmong([])
    if (!missing(next) && !block) {
      setBusy(true)
      timer.current = window.setTimeout(() => void work(next, d), 350)
    }
  }
  const people = byDay ? daily : need.users
  function setPeople(input: string) {
    const value = /^\d{1,3}(,\d{3})+$/.test(input) ? input.replaceAll(',', '') : input
    const n = Number(value)
    const valid = /^\d+$/.test(value) && n >= 1 && n <= 1_000_000
    setInvalidCount(valid ? '' : value)
    setDaily(valid && byDay ? n : undefined)
    adjust({ users: valid ? (byDay ? atOnceFrom(n, each) : n) : undefined })
  }
  const changeEach = (v: number) => { setEach(v); if (byDay && daily !== undefined) adjust({ users: atOnceFrom(daily, v) }) }
  function switchPeople(day: boolean) {
    if (day === byDay) return
    setByDay(day); setInvalidCount(''); setDaily(undefined)
    adjust({ users: undefined })
  }
  function resetDetails() {
    const next = daily === undefined ? need : { ...need, users: atOnceFrom(daily, 5) }
    invalidate()
    setNeed(next); setEach(5); setDetails({}); setBudget('')
    if (!missing(next)) void work(next, {})
  }
  // What the chosen speed means for this kind of use, in words a second. A token is about three quarters of a word.
  const pace = (feel: string) => { const p = PRESETS[need.kind ?? 'chat'], f = FEEL[feel]; return { first: p.first * f, words: 750 / (p.ms * f) } }
  const shown = pace(need.feel ?? 'normal')
  const round1 = (x: number) => (x >= 10 ? Math.round(x) : Math.round(x * 2) / 2).toLocaleString()
  const typical = need.kind ? PRESETS[need.kind] : null
  const reads = details.input ?? typical?.input ?? 1000, writes = details.output ?? typical?.output ?? 250
  const remembers = Math.max(details.context ?? 0, reads + writes)
  const touched = each !== 5 || budget !== '' || Object.values(details).some(v => v !== undefined)
  const started = touched || lines.length > 1 || draft !== '' || !byDay || !!invalidCount || SLOTS.some(s => need[s] !== undefined)

  /** A typed message, or a pressed choice (which says exactly which field it fills). */
  async function say(text: string, pressed?: Need) {
    if (busy || invalidBudget || !text.trim()) return
    window.clearTimeout(timer.current)
    const { fullSize, words } = pressed ? { fullSize: false, words: text } : splitPrecision(text)
    const d = fullSize ? { ...details, bits: 16 } : details
    if (fullSize) { invalidate(); setDetails(d) }
    const mine = ++turn.current
    setDraft('')
    setLines(l => [...l, { from: 'them', text: text.trim() }])
    // Claude reads a typed message when the server has a key. Any failure falls back to the fixed rules in ask.ts.
    let got = pressed, note: string | null = null
    if (!got && words && st?.reads_with_model) {
      setBusy(true)
      const r = await readText(words, need, asking).catch(() => null)
      if (mine !== turn.current) return
      setBusy(false)
      // The app asks the next question itself, so a question at the end of Claude's sentence would be asked twice.
      if (r) {
        got = read(words, choices, asking, r.fields)
        // Do not repeat a reader's explanation if the typed count or model overrode it.
        if (got.users === r.fields.users && got.model_id === r.fields.model_id) note = r.say?.replace(/(^|[.!]\s+)[^.!?]*\?\s*$/, '$1').trim() || null
      }
    }
    got ??= read(words, choices, asking)
    // Typed answers and buttons both carry the original count. Convert daily totals only once.
    let said: number | undefined, changedUnits = false
    if (got.users !== undefined) {
      setInvalidCount('')
      const count = headcount(words, got.users, byDay, each)
      if (!count) {
        invalidate()
        setNeed(n => ({ ...n, users: undefined }))
        setDaily(undefined)
        setLines(l => [...l, { from: 'us', text: T.oneCount }])
        return
      }
      said = count.daily
      changedUnits = said !== daily || (said !== undefined) !== byDay
      setByDay(said !== undefined)
      setDaily(said)
      got = { ...got, users: count.users }
    }
    // Just "llama" names two models: ask which, with only those as choices.
    const maybe = pressed || got.model_id ? [] : unsure(words, choices)
    const few = got.model_id ? [] : maybe.length ? maybe.map(m => m.id) : hasModelSize(words) ? [] : among
    setAmong(few)
    if (!pressed && !got.model_id && (hasModelSize(words) || maybe.length)) {
      // An unknown size or ambiguous family must not reuse the previous model.
      invalidate()
      setNeed({ ...need, ...got, model_id: undefined })
      if (!maybe.length) setLines(l => [...l, { from: 'us', text: T.needModel }])
      return
    }
    const fresh = SLOTS.filter(s => got[s] !== undefined && (got[s] !== need[s] || (s === 'users' && changedUnits)))
    if (fresh.length === 0 && fullSize) {
      if (asking) setLines(l => [...l, { from: 'us', text: T.sixteenSet }])
      else void work(need, d)
      return
    }
    if (fresh.length === 0) {
      const reply = note ?? (asking ? T.missed : T.missedChange)
      setLines(l => [...l, { from: 'us', text: reply }])
      return
    }
    const next = { ...need, ...got }, still = missing(next)
    const understood = `${T.got} ${fresh.map(s => s === 'users' && said !== undefined ? `${said.toLocaleString()} ${T.peopleDay}` : show(s, next, true)).join(', ')}.`
    setNeed(next)
    setLines(l => [...l, { from: 'us', text: `${note ? `${note} ` : ''}${understood}` }])
    if (!still) void work(next, d)
  }
  const send = (e: FormEvent) => { e.preventDefault(); void say(draft) }
  function again() {
    invalidate()
    setNeed({}); setDetails({}); setAmong([]); setByDay(true); setEach(5)
    setDaily(undefined); setLines(FIRST); setDraft(''); setInvalidCount('')
    setBudget(''); setHours(String(MONTH_HOURS))
  }

  const best = result?.options.find(o => o.available !== false), rest = result?.options.filter(o => o !== best && gpus(o.gpus) !== (best && gpus(best.gpus))) ?? []
  const saving = result?.by_habit && best?.per_month != null ? result.by_habit.per_month - best.per_month : 0

  const pricing: string[] = []
  if (best?.per_hour != null) {
    const rate = money(best.per_hour, true), total = runtimeCost(best.per_hour, hours)
    if (best.per_month != null) pricing.push(`${rate} × ${MONTH_HOURS} ${R.cost.totalHours} = ${quoteMoney(best.per_month)}`)
    if (total !== null && Number(hours) !== MONTH_HOURS) {
      pricing.push(`${rate} × ${Number(hours)} ${Number(hours) === 1 ? R.cost.hour : R.cost.totalHours} = ${quoteMoney(total)}`)
    }
  }

  return (
    <section className="sell">
      <div className="card talk">
        <div className="quote-grid">
          <div className="conversation">
            <div className="row">
              <h2 className="big">{R.title}</h2>
              {started && <button type="button" className="link right" onClick={again}>{T.again}</button>}
            </div>
            <div className="log" ref={log} role="log" aria-live="polite">
              {lines.map((l, i) => <p key={i} className={l.from}><span className="who">{l.from === 'us' ? T.us : T.you}</span>{l.text}</p>)}
              {busy && <p className="us"><span className="who">{T.us}</span>{W.loading}</p>}
            </div>
            {!busy && !invalidBudget && asking && (
              <>
                <p className="question" aria-live="polite">{question}</p>
                <div className="picks" role="group" aria-label={question}>
                  {asking === 'kind' && Object.entries(W.kinds).map(([k, v]) => <button type="button" key={k} onClick={() => void say(v, { kind: k })}>{v}</button>)}
                  {asking === 'model_id' && choices.filter(m => among.length === 0 || among.includes(m.id)).map(m => <button type="button" key={m.id} onClick={() => void say(m.name, { model_id: m.id })}>{m.name}</button>)}
                  {asking === 'users' && (byDay ? PEOPLE_DAY : PEOPLE).map(n => <button type="button" key={n} onClick={() => void say(n.toLocaleString(), { users: n })}>{n.toLocaleString()}</button>)}
                  {asking === 'feel' && Object.entries(W.feel).map(([k, v]) => <button type="button" key={k} onClick={() => void say(v, { feel: k })}>{v}</button>)}
                </div>
              </>
            )}
            {offerEight && details.bits === undefined && !busy && !asking && (
              <div role="status">
                <p>{T.noSixteen}</p>
                <button type="button" disabled={!!draft.trim()} onClick={() => {
                  // The confirmation applies to this estimate. Leave the slider in its default mode.
                  setLines(l => [...l, { from: 'them', text: T.tryEight }])
                  void work(need, { ...details, bits: 8 })
                }}>{T.tryEight}</button>
              </div>
            )}
            {best && <p className="quote-jump"><a href="#estimate">{T.view} · {gpus(best.gpus)}{best.per_hour != null && ` · ${money(best.per_hour, true)} ${M.perHour}`}</a></p>}
            <form className="say" onSubmit={send}>
              <input aria-label={T.boxLabel} placeholder={T.box} value={draft} onChange={e => setDraft(e.target.value)} autoComplete="off" />
              <button className="primary" disabled={busy || invalidBudget || !draft.trim()}>{T.send}</button>
            </form>
          </div>
          <div className="quote-settings">
            <h3>{T.settings}</h3>
            <div className="quote-fields">
              <label>{T.slot.kind}
                <select value={need.kind ?? ''} onChange={e => adjust({ kind: e.target.value })}>
                  <option value="" disabled>{T.needed}</option>
                  {Object.entries(W.kinds).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select></label>
              <label>{T.slot.model_id}
                <select value={need.model_id ?? ''} onChange={e => adjust({ model_id: e.target.value })}>
                  <option value="" disabled>{T.needed}</option>
                  {choices.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}
                </select></label>
            </div>
            {known.error && <p className="error" role="alert">{T.modelError} <button type="button" onClick={() => setRetry(x => x + 1)}>{T.retry}</button></p>}
            <div className="headcount">
              <div className="row">
                <label htmlFor="quote-people">{T.count}</label>
                <div className="segments" role="group" aria-label={T.count}>
                  <button type="button" aria-pressed={byDay} onClick={() => switchPeople(true)}>{T.dayMode}</button>
                  <button type="button" aria-pressed={!byDay} onClick={() => switchPeople(false)}>{T.peakMode}</button>
                </div>
                <input type="text" inputMode="numeric" id="quote-people" aria-label={byDay ? T.daily : T.atOnce}
                  placeholder={T.needed} aria-invalid={!!invalidCount} value={invalidCount || (people ?? '')}
                  onChange={e => setPeople(e.target.value)} />
              </div>
              <input type="range" aria-label={T.scale} min={0} max={120} step={1}
                aria-valuetext={people === undefined ? T.needed : `${people.toLocaleString()} ${byDay ? T.daily : T.atOnce}`}
                value={people === undefined ? 0 : toStop(people)}
                onChange={e => setPeople(String(fromStop(Number(e.target.value))))}
                onPointerUp={e => { if (people === undefined && e.currentTarget.value === '0') setPeople('1') }}
                onKeyDown={e => { if (people === undefined && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); setPeople('1') } }} />
              {invalidCount && <p className="error" role="alert">{T.countError}</p>}
              {byDay && need.users !== undefined && <p className="muted">{T.thatIs} {need.users.toLocaleString()} {T.atOnceTail}{' '}
                {T.peakSource} {each} {each === 1 ? T.oneEachDay : T.eachDay}</p>}
            </div>
            <div className="row">
              <span>{T.speed}</span>
              {Object.keys(costs).length > 0 && <span className="muted right">{T.pricesMonth}</span>}
            </div>
            <div className="segments speed" role="group" aria-label={T.speed}>
              {FEELS.map(f => <button type="button" key={f} aria-pressed={need.feel === f} onClick={() => adjust({ feel: f })}>
                {W.feel[f]}{costs[f] && <span>{costs[f]}</span>}
              </button>)}
            </div>
            {need.feel && <p className="muted">{T.firstWords} {round1(shown.first)} {shown.first === 1 ? T.secondThen : T.secondsThen} {round1(shown.words)} {T.wordsASecond}{' '}
              {shown.words <= READING_WORDS_A_SECOND * 1.5 ? T.asReaders : shown.words > READING_WORDS_A_SECOND * 3 ? T.pastReaders : T.aheadReaders}</p>}
          </div>
        </div>
        <details className="more">
          <summary>{T.detailsTitle}{invalidBudget && <span className="error"> · {T.budgetError}</span>}</summary>
          {!typical ? <p className="muted">{T.detailsWait}</p> : (
            <>
              <p className="muted">{T.detailsHint} {touched && <button type="button" className="link" onClick={resetDetails}>{T.resetDetails}</button>}</p>
              <div className="scales">
                {byDay && (
                  <label className="has">{T.each}
                    <b>{each}</b>
                    <input type="range" min={0} max={EACH.length - 1} aria-valuetext={String(each)} step={1} value={nearest(EACH, each)} onChange={e => changeEach(EACH[Number(e.target.value)])} />
                    <span className="why">{T.eachWhy}</span></label>
                )}
                <label className={details.input === undefined ? undefined : 'has'}>{T.reads}
                  <b>{T.aboutWords} {inWords(reads)} {T.words}{details.input === undefined && <span className="tag">{T.typical}</span>}</b>
                  <input type="range" min={0} max={READS.length - 1} aria-valuetext={`${inWords(reads)} ${T.words}`} step={1} value={nearest(READS, reads)} onChange={e => adjust({}, { input: READS[Number(e.target.value)] })} />
                  <span className="why">{T.readsWhy}</span></label>
                <label className={details.output === undefined ? undefined : 'has'}>{T.writes}
                  <b>{T.aboutWords} {inWords(writes)} {T.words}{details.output === undefined && <span className="tag">{T.typical}</span>}</b>
                  <input type="range" min={0} max={WRITES.length - 1} aria-valuetext={`${inWords(writes)} ${T.words}`} step={1} value={nearest(WRITES, writes)} onChange={e => adjust({}, { output: WRITES[Number(e.target.value)] })} />
                  <span className="why">{T.writesWhy}</span></label>
                <label className={details.context === undefined ? undefined : 'has'}>{T.remembers}
                  <b>{T.aboutWords} {inWords(remembers)} {T.words}{details.context === undefined && <span className="tag">{T.typical}</span>}</b>
                  <input type="range" min={0} max={REMEMBERS.length - 1} aria-valuetext={`${inWords(remembers)} ${T.words}`} step={1} value={nearest(REMEMBERS, remembers)} onChange={e => adjust({}, { context: REMEMBERS[Number(e.target.value)] })} />
                  <span className="why">{T.remembersWhy}</span></label>
                <label className={details.bits === undefined ? undefined : 'has'}>{T.stored}
                  <b>{T.storedAs[String(details.bits ?? 'auto')]}</b>
                  <input type="range" min={0} max={STORED.length - 1} aria-valuetext={T.storedAs[String(details.bits ?? 'auto')]} step={1} value={STORED.indexOf(String(details.bits ?? 'auto'))}
                    onChange={e => adjust({}, { bits: STORED[Number(e.target.value)] === 'auto' ? undefined : Number(STORED[Number(e.target.value)]) })} />
                  <span className="why">{T.storedWhy}</span></label>
                <label className={details.budget === undefined ? undefined : 'has'}>{T.budget}
                  <input type="text" inputMode="decimal" placeholder={T.budgetUnit} value={budget} aria-invalid={invalidBudget}
                    onChange={e => {
                      const value = e.target.value
                      setBudget(value)
                      adjust({}, { budget: value === '' ? undefined : Number(value) }, badBudget(value))
                    }} />
                  <span className={invalidBudget ? 'error' : 'why'}>{invalidBudget ? T.budgetError : T.budgetWhy}</span></label>
              </div>
            </>
          )}
        </details>
      </div>

      {result && !best && <p className="card">{rest[0]?.reason ?? R.none}</p>}
      {result && best && (
        <div aria-live="polite">
          <article className="card answer" id="estimate" tabIndex={-1}>
            <div>
              <p className="muted">{R.sellThem}</p>
              <p className="pick">{gpus(best.gpus)}</p>
              <p>{best.reason}</p>
              {best.range && best.range.low !== best.range.high && <p className="muted">{R.between} {best.range.low} {R.and} {best.range.high} {R.gpusRange}</p>}
              {result.traffic && <p className="note">{R.sizedFor} <b>{Math.round(result.traffic.requests_per_hour).toLocaleString()}</b> {R.requestsAnHour} {result.traffic.people.toLocaleString()} {R.peopleEach} {result.traffic.seconds_between_requests} {R.secondsKept} {Math.round(100 - result.traffic.spare_percent)}% {R.ofCapacity}</p>}
              <p className="muted">{R.speedFrom} {best.evidence
                ? <>{best.evidence.source_url ? <a href={best.evidence.source_url} target="_blank" rel="noreferrer">{best.evidence.note}</a> : best.evidence.note} <span className="tag">{best.evidence.kind}</span></>
                : <>{R.fromSpecs} <span className="tag">{R.cost.calculated}</span></>}</p>
              <Fit o={best} />
              <p className="note">{T.storedAs[String(result.form.bits)]} {result.form.bits < 16 && R.lowerPrecision}</p>
            </div>
            <div>
              <QuoteCost option={best} hours={hours} onHours={setHours} />
              {saving > 0 && <p className="note"><b>{quoteMoney(saving)} {R.less}</b> {gpus(result.by_habit!.gpus)}, {R.habit}</p>}
              {best.ms_per_token && <p className="muted">{M.speed}: {num(best.ms_per_token)} ms <span className="tag">{best.ms_per_token.tag}</span><br />{M.restsOn} {best.rests_on}.</p>}
            </div>
            <Math_ lines={[
              ...pricing,
              ...(daily !== undefined ? [T.peakMath] : []),
              ...result.assumptions,
              // The booking term belongs to the fleet calendar. List quotes only show hourly and monthly costs.
              ...result.working.filter(line => !line.startsWith('Term cost uses ')),
              ...(best.working ?? []),
            ]} />
          </article>
          {rest.length > 0 && (
            <><h3>{R.other}</h3>
              <div className="options">{rest.map(o => (
                <article key={o.label} className={`card option${o.available === false ? ' off' : ''}`}>
                  <p className="muted">{o.label}</p><p className="big">{gpus(o.gpus)}</p>
                  {o.per_hour !== null && <p><b>{money(o.per_hour, true)}</b> {M.perHour}</p>}
                  {o.per_month !== null && <p><b>{quoteMoney(o.per_month)}</b> {M.perMonth}</p>}
                  <p>{o.reason}</p><Math_ lines={o.working ?? []} />
                </article>
              ))}</div></>
          )}
          <p className="muted">{R.estimate} <Link to="/">{R.seeItRun}</Link></p>
        </div>
      )}
    </section>
  )
}
