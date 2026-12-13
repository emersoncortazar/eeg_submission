// At the top of the Lightning tab: what the customer needs goes in, and the GPU to sell them comes out, with the reason.
// The answer is all the server's (POST /match, fleet "lightning_list"). It is shown once the server says it can answer (recommend_ready on GET /status).
import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, match, models as listModels, num, readText } from '../api'
import { SLOTS, atOnceFrom, headcount, missing, read, splitPrecision, statedUsers, unsure } from '../ask'
import type { Need, Slot } from '../ask'
import { gpus, money } from '../format'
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
const FIRST: Line[] = [{ from: 'us', text: `${T.hello} ${T.ask.kind}` }]
const PEOPLE = [10, 50, 200, 1000]
const FEELS = ['relaxed', 'normal', 'fast']
// The people scale runs from 1 to 100,000 in even steps of size, not of count: stop 0 is 1, stop 40 is 100, stop 100 is 100,000.
const fromStop = (stop: number) => { const n = 10 ** (stop / 20), unit = 10 ** Math.max(0, Math.floor(Math.log10(n)) - 1); return Math.max(1, Math.round(n / unit) * unit) }
const toStop = (people: number, top = 100) => Math.min(top, Math.max(0, Math.round(20 * Math.log10(people))))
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
  const [costs, setCosts] = useState<Record<string, number | null>>({})   // a month, at each speed, for the same customer
  const [busy, setBusy] = useState(false)
  const [offerEight, setOfferEight] = useState(false)
  const [result, setResult] = useState<MatchResult | null>(null)
  const known = useLoad(listModels, [])
  // The two smallest run on our laptops; nobody sizes a data center GPU for them.
  const choices = known.data?.models.filter(m => m.params_billion >= 2) ?? []
  const asking = missing(need)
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

  async function work(n: Need, d: Details = details, quiet = false) {
    invalidate()
    const mine = turn.current
    setBusy(true)
    try {
      const got = await solve(n, d)
      if (mine !== turn.current) return
      setResult(got)
      if (!quiet) setLines(l => [...l, { from: 'us', text: T.done }])
      // What the other two speeds would cost this same customer, so "fast" is a choice with a price on it.
      const month = (r: MatchResult) => r.options.find(o => o.available !== false)?.per_month ?? null
      const others = await Promise.all(FEELS.filter(f => f !== n.feel).map(f => solve({ ...n, feel: f }, d).then(r => [f, month(r)] as const, () => [f, null] as const)))
      if (mine === turn.current) setCosts(Object.fromEntries([[n.feel!, month(got)], ...others]))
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
  function adjust(patch: Need, dPatch: Details = {}) {
    const next = { ...need, ...patch }, d = { ...details, ...dPatch }
    invalidate()
    setNeed(next); setDetails(d); setAmong([])
    if (!missing(next)) {
      setBusy(true)
      timer.current = window.setTimeout(() => void work(next, d, true), 350)
    }
  }
  const setPeople = (stop: string) => {
    const n = fromStop(Number(stop))
    if (byDay) { setDaily(n); adjust({ users: atOnceFrom(n, each) }) } else adjust({ users: n })
  }
  const changeEach = (v: number) => { setEach(v); if (byDay && daily !== undefined) adjust({ users: atOnceFrom(daily, v) }) }
  const switchPeople = () => { invalidate(); setByDay(!byDay); setDaily(undefined); setNeed(n => ({ ...n, users: undefined })) }
  // What the chosen speed means for this kind of use, in words a second. A token is about three quarters of a word.
  const pace = (feel: string) => { const p = PRESETS[need.kind ?? 'chat'], f = FEEL[feel]; return { first: p.first * f, words: 750 / (p.ms * f) } }
  const shown = pace(need.feel ?? 'normal')
  const round1 = (x: number) => (x >= 10 ? Math.round(x) : Math.round(x * 2) / 2).toLocaleString()
  const setFeel = (stop: string) => adjust({ feel: FEELS[Number(stop)] })
  const typical = need.kind ? PRESETS[need.kind] : null
  const reads = details.input ?? typical?.input ?? 1000, writes = details.output ?? typical?.output ?? 250
  const remembers = Math.max(details.context ?? 0, reads + writes)
  const touched = Object.values(details).some(v => v !== undefined)

  /** A typed message, or a pressed choice (which says exactly which field it fills). */
  async function say(text: string, pressed?: Need) {
    if (busy || !text.trim()) return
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
        const stated = statedUsers(words)
        got = stated === undefined ? r.fields : { ...r.fields, users: stated }
        note = r.say?.replace(/(^|[.!]\s+)[^.!?]*\?\s*$/, '$1').trim() || null
      }
    }
    got ??= read(words, choices, asking)
    // Typed answers and buttons both carry the original count. Convert daily totals only once.
    let said: number | undefined, changedUnits = false
    if (got.users !== undefined) {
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
    const few = got.model_id ? [] : maybe.length ? maybe.map(m => m.id) : among
    setAmong(few)
    const names = choices.filter(m => few.includes(m.id)).map(m => m.name)
    const q = (s: Slot) => s === 'model_id' && names.length ? `${T.which} ${names.join(` ${T.or} `)}?` : s === 'users' && byDay ? T.askDaily : T.ask[s]
    const fresh = SLOTS.filter(s => got[s] !== undefined && (got[s] !== need[s] || (s === 'users' && changedUnits)))
    if (fresh.length === 0 && fullSize) {
      if (asking) setLines(l => [...l, { from: 'us', text: T.sixteenSet + ' ' + q(asking) }])
      else void work(need, d)
      return
    }
    if (fresh.length === 0) {
      const reply = maybe.length ? `${note ? `${note} ` : ''}${q('model_id')}` : asking ? `${note ?? T.missed} ${q(asking)}` : note ?? T.missedChange
      setLines(l => [...l, { from: 'us', text: reply }])
      return
    }
    const next = { ...need, ...got }, still = missing(next)
    const understood = `${T.got} ${fresh.map(s => s === 'users' && said !== undefined ? `${said.toLocaleString()} ${T.peopleDay}` : show(s, next, true)).join(', ')}.`
    setNeed(next)
    setLines(l => [...l, { from: 'us', text: `${note ? `${note} ` : ''}${understood} ${still ? q(still) : T.working}` }])
    if (!still) void work(next, d)
  }
  const send = (e: FormEvent) => { e.preventDefault(); void say(draft) }
  const again = () => { invalidate(); setNeed({}); setDetails({}); setAmong([]); setByDay(true); setEach(5); setDaily(undefined); setLines(FIRST); setDraft('') }

  const best = result?.options.find(o => o.available !== false), rest = result?.options.filter(o => o !== best && gpus(o.gpus) !== (best && gpus(best.gpus))) ?? []
  const saving = result?.by_habit && best?.per_month != null ? result.by_habit.per_month - best.per_month : 0

  return (
    <section className="sell">
      <div className="card talk">
        <h2 className="big">{R.title}</h2>
        <div className="scales">
          <label className={need.kind ? 'has' : undefined}>{T.slot.kind}
            <select value={need.kind ?? ''} onChange={e => adjust({ kind: e.target.value })}>
              <option value="" disabled>{T.needed}</option>
              {Object.entries(W.kinds).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select></label>
          <label className={need.model_id ? 'has' : undefined}>{T.slot.model_id}
            <select value={need.model_id ?? ''} onChange={e => adjust({ model_id: e.target.value })}>
              <option value="" disabled>{T.needed}</option>
              {choices.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select></label>
          {/* A scale that starts where the hand lands does not report a change, so a press counts as well as a drag. */}
          <div className={`scale${need.users === undefined ? '' : ' has'}`}>
            <label>{byDay ? T.daily : T.atOnce}
              <b>{need.users === undefined ? T.needed : (byDay ? daily ?? need.users : need.users).toLocaleString()}</b>
              <input type="range" min={0} max={byDay ? 120 : 100} step={1} value={need.users === undefined ? 0 : toStop(byDay ? daily ?? need.users : need.users, byDay ? 120 : 100)}
                onChange={e => setPeople(e.target.value)} onPointerUp={e => setPeople(e.currentTarget.value)} onKeyUp={e => setPeople(e.currentTarget.value)} />
              <span className="ends"><span>1</span><span>{byDay ? '1,000,000' : '100,000'}</span></span></label>
            {byDay && need.users !== undefined && <span className="why">{T.thatIs} {need.users.toLocaleString()} {T.atOnceTail}</span>}
            <button type="button" className="link" onClick={switchPeople}>{byDay ? T.knowAtOnce : T.knowDaily}</button>
          </div>
          <div className={`scale${need.feel ? ' has' : ''}`}>
            <label>{T.speed}
              <b>{need.feel ? W.feel[need.feel] : T.needed}</b>
              <input type="range" min={0} max={2} step={1} value={need.feel ? FEELS.indexOf(need.feel) : 1}
                onChange={e => setFeel(e.target.value)} onPointerUp={e => setFeel(e.currentTarget.value)} onKeyUp={e => setFeel(e.currentTarget.value)} />
              <span className="ends">{FEELS.map(f => <span key={f}>{W.feel[f]}{f in costs && <><br />{costs[f] === null ? T.noFit : money(costs[f]!)}</>}</span>)}</span></label>
            <span className="why">{T.firstWords} {round1(shown.first)} {shown.first === 1 ? T.secondThen : T.secondsThen} {round1(shown.words)} {T.wordsASecond}{' '}
              {shown.words <= READING_WORDS_A_SECOND * 1.5 ? T.asReaders : shown.words > READING_WORDS_A_SECOND * 3 ? T.pastReaders : T.aheadReaders}
              {Object.keys(costs).length > 0 && <> {T.pricesMonth}</>}</span>
          </div>
        </div>
        <details className="more" open={need.kind !== undefined}>
          <summary>{T.detailsTitle}</summary>
          {!typical ? <p className="muted">{T.detailsWait}</p> : (
            <>
              <p className="muted">{T.detailsHint} {touched && <button type="button" className="link" onClick={() => { setDetails({}); if (!missing(need)) void work(need, {}, true); else invalidate() }}>{T.resetDetails}</button>}</p>
              <div className="scales">
                {byDay && (
                  <label className="has">{T.each}
                    <b>{each}</b>
                    <input type="range" min={0} max={EACH.length - 1} step={1} value={nearest(EACH, each)} onChange={e => changeEach(EACH[Number(e.target.value)])} />
                    <span className="why">{T.eachWhy}</span></label>
                )}
                <label className={details.input === undefined ? undefined : 'has'}>{T.reads}
                  <b>{T.aboutWords} {inWords(reads)} {T.words}{details.input === undefined && <span className="tag">{T.typical}</span>}</b>
                  <input type="range" min={0} max={READS.length - 1} step={1} value={nearest(READS, reads)} onChange={e => adjust({}, { input: READS[Number(e.target.value)] })} />
                  <span className="why">{T.readsWhy}</span></label>
                <label className={details.output === undefined ? undefined : 'has'}>{T.writes}
                  <b>{T.aboutWords} {inWords(writes)} {T.words}{details.output === undefined && <span className="tag">{T.typical}</span>}</b>
                  <input type="range" min={0} max={WRITES.length - 1} step={1} value={nearest(WRITES, writes)} onChange={e => adjust({}, { output: WRITES[Number(e.target.value)] })} />
                  <span className="why">{T.writesWhy}</span></label>
                <label className={details.context === undefined ? undefined : 'has'}>{T.remembers}
                  <b>{T.aboutWords} {inWords(remembers)} {T.words}{details.context === undefined && <span className="tag">{T.typical}</span>}</b>
                  <input type="range" min={0} max={REMEMBERS.length - 1} step={1} value={nearest(REMEMBERS, remembers)} onChange={e => adjust({}, { context: REMEMBERS[Number(e.target.value)] })} />
                  <span className="why">{T.remembersWhy}</span></label>
                <label className={details.bits === undefined ? undefined : 'has'}>{T.stored}
                  <b>{T.storedAs[String(details.bits ?? 'auto')]}</b>
                  <input type="range" min={0} max={STORED.length - 1} step={1} value={STORED.indexOf(String(details.bits ?? 'auto'))}
                    onChange={e => adjust({}, { bits: STORED[Number(e.target.value)] === 'auto' ? undefined : Number(STORED[Number(e.target.value)]) })} />
                  <span className="why">{T.storedWhy}</span></label>
                <label className={details.budget === undefined ? undefined : 'has'}>{T.budget}
                  <input type="number" min={0} step={100} placeholder={T.budgetUnit} value={details.budget ?? ''}
                    onChange={e => adjust({}, { budget: e.target.value === '' ? undefined : Number(e.target.value) })} />
                  <span className="why">{T.budgetWhy}</span></label>
              </div>
            </>
          )}
        </details>
        <div className="log" ref={log} role="log" aria-live="polite">
          {lines.map((l, i) => <p key={i} className={l.from}><span className="who">{l.from === 'us' ? T.us : T.you}</span>{l.text}</p>)}
          {busy && <p className="us"><span className="who">{T.us}</span>{W.loading}</p>}
        </div>
        {!busy && asking && (
          <div className="picks" role="group" aria-label={T.ask[asking]}>
            {asking === 'kind' && Object.entries(W.kinds).map(([k, v]) => <button type="button" key={k} onClick={() => void say(v, { kind: k })}>{v}</button>)}
            {asking === 'model_id' && choices.filter(m => among.length === 0 || among.includes(m.id)).map(m => <button type="button" key={m.id} onClick={() => void say(m.name, { model_id: m.id })}>{m.name}</button>)}
            {asking === 'users' && (byDay ? PEOPLE_DAY : PEOPLE).map(n => <button type="button" key={n} onClick={() => void say(n.toLocaleString(), { users: n })}>{n.toLocaleString()}</button>)}
            {asking === 'feel' && Object.entries(W.feel).map(([k, v]) => <button type="button" key={k} onClick={() => void say(v, { feel: k })}>{v}</button>)}
          </div>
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
        <form className="say" onSubmit={send}>
          <input aria-label={T.boxLabel} placeholder={T.box} value={draft} onChange={e => setDraft(e.target.value)} autoComplete="off" />
          <button className="primary" disabled={busy || !draft.trim()}>{T.send}</button>
          {lines.length > 1 && <button type="button" onClick={again} disabled={busy}>{T.again}</button>}
        </form>
        {known.error && <p className="error" role="alert">{known.error}</p>}
      </div>

      {result && !best && <p className="card">{rest[0]?.reason ?? R.none}</p>}
      {result && best && (
        <div aria-live="polite">
          <article className="card answer">
            <div>
              <p className="muted">{R.sellThem}</p>
              <p className="pick">{gpus(best.gpus)}</p>
              <p>{best.reason}</p>
              {best.range && best.range.low !== best.range.high && <p className="muted">{R.between} {best.range.low} {R.and} {best.range.high} {R.gpusRange}</p>}
              {result.traffic && <p className="note">{R.sizedFor} <b>{Math.round(result.traffic.requests_per_hour).toLocaleString()}</b> {R.requestsAnHour} {result.traffic.people.toLocaleString()} {R.peopleEach} {result.traffic.seconds_between_requests} {R.secondsKept} {Math.round(100 - result.traffic.spare_percent)}% {R.ofCapacity}</p>}
              <p className="muted">{R.speedFrom} {best.evidence
                ? <>{best.evidence.source_url ? <a href={best.evidence.source_url} target="_blank" rel="noreferrer">{best.evidence.note}</a> : best.evidence.note} <span className="tag">{best.evidence.kind}</span></>
                : <>{R.fromSpecs} <span className="tag">calculated</span></>}</p>
              <Fit o={best} />
              <p className="note">{T.storedAs[String(result.form.bits)]} {result.form.bits < 16 && R.lowerPrecision}</p>
            </div>
            <div>
              {best.per_month !== null ? (
                <><p className="cost"><b>{money(best.per_month)}</b> {M.perMonth} <span className="tag">calculated</span></p>
                  {best.per_hour !== null && <p className="muted">{money(best.per_hour, true)} {M.perHour}, {R.onLightning}</p>}</>
              ) : <p className="cost">{W.prices.onRequest}</p>}
              {saving > 0 && <p className="note"><b>{money(saving)} {R.less}</b> {gpus(result.by_habit!.gpus)}, {R.habit}</p>}
              {best.ms_per_token && <p className="muted">{M.speed}: {num(best.ms_per_token)} ms <span className="tag">{best.ms_per_token.tag}</span><br />{M.restsOn} {best.rests_on}.</p>}
            </div>
            <Math_ lines={[...result.assumptions, ...result.working, ...(best.working ?? [])]} />
          </article>
          {rest.length > 0 && (
            <><h3>{R.other}</h3>
              <div className="options">{rest.map(o => (
                <article key={o.label} className={`card option${o.available === false ? ' off' : ''}`}>
                  <p className="muted">{o.label}</p><p className="big">{gpus(o.gpus)}</p>
                  {o.per_month !== null && <p><b>{money(o.per_month)}</b> {M.perMonth}</p>}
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
