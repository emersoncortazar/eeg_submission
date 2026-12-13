// A first working desk so the path of a deal can be tried end to end. Sacha owns this screen (C19, C20).
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import type { DeskAction, Machine } from '../types'
import { addPartner, allDeals, dealAction, machines, partners, removeDeal, removeMachine, removePartner, startTraining, stopTraining } from '../api'
import { AddMachine } from '../components/AddMachine'
import { ConflictPair } from '../components/desk/ConflictPair'
import { EditAllocations } from '../components/desk/EditAllocations'
import { LoadSheet } from '../components/desk/LoadSheet'
import { PriceBox } from '../components/desk/PriceBox'
import { QuickCheck } from '../components/desk/QuickCheck'
import { SellerDeal } from '../components/desk/SellerDeal'
import { useOffer } from '../components/LaptopQuote'
import { laptopSetup } from '../desk'
import { requirements } from '../laptop'
import { useStatus } from '../components/Layout'
import { ago, length, whenLong } from '../format'
import { useCellLabels } from '../hig'
import { useLoad } from '../useLoad'
import { W } from '../words'
import './pages.css'

const D = W.desk
type Tab = 'requests' | 'partners' | 'machines'

const question = requirements('ask', 0, '', 'any')

function LaptopSetup({ rows }: { rows: Machine[] }) {
  const R = D.rates
  const setup = laptopSetup(rows)
  // The quote API knows which tests still count after a laptop rejoined.
  // No prompt, reservation or job is sent.
  const { data, error } = useOffer(setup.total ? question : null, 0)
  if (!setup.total) return null
  const noTests = data && !data.models.length
  return (
    <section className="card laptop-setup" aria-label={R.title}>
      <div className="row">
        <div><span className="muted">{R.saved}</span>
          <strong>{setup.priced} {W.board.of} {setup.total} {setup.total === 1 ? R.one : R.online}</strong>
        </div>
        <div><span className="muted">{R.tests}</span>
          <strong>{error ? R.testError : !data ? R.checking : data.models.join(', ') || R.noTest}</strong>
        </div>
        <Link to={noTests ? '/rent?task=train' : '/rent'} className="right">{noTests ? R.tryTraining : R.tryQuote}</Link>
      </div>
      {noTests && <div className="setup-help">
        {setup.testing && <p>{R.working}</p>}
        {setup.agent && <p>{R.agent}</p>}
        {setup.browser && <p>{R.browser}</p>}
      </div>}
    </section>
  )
}

export function Desk() {
  const st = useStatus()
  const pm = st?.period_minutes ?? 10
  useCellLabels()
  const [params, setParams] = useSearchParams()
  const selected = params.get('tab')
  const tab: Tab = selected === 'machines' || selected === 'partners' ? selected : 'requests'
  const [tick, setTick] = useState(0)
  const again = () => setTick(t => t + 1)
  const deals = useLoad(allDeals, [tick], 3000)
  const people = useLoad(partners, [tick], 10000)
  const fleet = useLoad(machines, [tick], 3000)
  const [error, setError] = useState<string | null>(null)
  const [copied, setCopied] = useState<number | null>(null)
  const [name, setName] = useState('')
  const [kind, setKind] = useState('integrator')
  const [sell, setSell] = useState<string[]>([])
  const [editing, setEditing] = useState<number | null>(null)
  const [pair, setPair] = useState<number[] | null>(null)
  const [open, setOpen] = useState<'seller' | 'check' | 'sheet' | null>(null)
  const nameOf = (chip: string) => fleet.data?.machines.find(m => m.chip_id === chip)?.name ?? chip
  const problem = error ?? deals.error ?? people.error ?? fleet.error

  const [trainFor, setTrainFor] = useState(30)
  const task = (p: Promise<unknown>) => { setError(null); p.then(again, e => setError(e instanceof Error ? e.message : W.errors.generic)) }
  const act = (id: number, a: DeskAction) =>
    dealAction(id, a).then(again, e => setError(e instanceof Error ? e.message : W.errors.generic))
  const copy = (id: number, link: string) =>
    navigator.clipboard.writeText(location.origin + link).then(() => setCopied(id), () => setError(location.origin + link))
  async function add(e: FormEvent) {
    e.preventDefault(); setError(null)
    try {
      await addPartner({ name, kind, allocations: sell.map(chip => ({ chip, max_gpus: 1 })) })
      setName(''); setSell([]); again()
    } catch (err) { setError(err instanceof Error ? err.message : W.errors.generic) }
  }

  return (
    <div className="hig page desk-page">
      <header className="page-head"><h1>{D.title}</h1><p className="lead">{D.lead}</p></header>
      <div className="tabs" role="tablist">
        {(['requests', 'partners', 'machines'] as Tab[]).map(t => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setParams({ tab: t })}>{D[t]}</button>
        ))}
      </div>
      {problem && <p className="error" role="alert">{problem}</p>}

      {tab === 'requests' && deals.data && deals.data.deals.length > 0 && (
        <div className="desk-stats" role="status">
          {(['requested', 'approved', 'signed'] as const).map(k => (
            <div key={k} className="card"><span className="muted">{W.deals.status[k]}</span>
              <b>{deals.data!.deals.filter(d => d.status === k).length}</b><span className="muted small">{D.dealsWord}</span></div>
          ))}
          <div className="card"><span className="muted">{D.conflictsTitle}</span>
            <b>{deals.data.deals.filter(d => d.conflict).length}</b><span className="muted small">{D.dealsWord}</span></div>
        </div>
      )}
      {tab === 'requests' && (
        <div className="toolbar">
          <button aria-expanded={open === 'seller'} onClick={() => setOpen(o => o === 'seller' ? null : 'seller')}>{D.seller.open}</button>
          <button aria-expanded={open === 'check'} onClick={() => setOpen(o => o === 'check' ? null : 'check')}>{D.check.open}</button>
          <button aria-expanded={open === 'sheet'} onClick={() => setOpen(o => o === 'sheet' ? null : 'sheet')}>{D.sheet.open}</button>
        </div>
      )}
      {tab === 'requests' && open === 'seller' && <SellerDeal machines={fleet.data?.machines ?? []} partners={people.data?.partners ?? []} periodMinutes={pm} done={again} />}
      {tab === 'requests' && open === 'check' && <QuickCheck machines={fleet.data?.machines ?? []} periodMinutes={pm} />}
      {tab === 'requests' && open === 'sheet' && <LoadSheet done={again} />}
      {tab === 'requests' && pair && (
        <ConflictPair deals={(deals.data?.deals ?? []).filter(d => pair.includes(d.id))} periodMinutes={pm}
          act={(id, a) => act(id, a)} close={() => setPair(null)} />
      )}
      {tab === 'requests' && (deals.data?.deals.length === 0 ? <p className="card empty">{W.empty.requests}</p> : (
        <div className="scroll"><table>
          <thead><tr><th>From</th><th>Customer</th><th>On</th><th>Starts</th><th>Length</th><th>Status</th><th></th></tr></thead>
          <tbody>{deals.data?.deals.map(d => (
            <tr key={d.id}>
              <td>{d.partner ?? d.seller_name}</td>
              <td>{d.end_customer}{d.conflict && <><br /><span className="flag">{D.conflict} {d.conflicts_with?.join(', ')}</span>{' '}
                <button onClick={() => setPair([d.id, ...(d.conflicts_with ?? [])])}>{D.pair.compare}</button></>}</td>
              <td>{d.count} x {d.chip_name}</td><td>{whenLong(d.start, pm)}</td><td>{length(d.periods, pm)}</td>
              <td><span className={'status ' + d.status}>{W.deals.status[d.status]}</span>
                {d.job && <><br /><small>{d.job.stopping && !['stopped', 'failed'].includes(d.job.status) ? D.job.stopping : D.job[d.job.status]}
                  {d.model_id ? ` (${d.model_id})` : ''}{d.job.note && d.job.status === 'failed' ? `: ${d.job.note}` : ''}</small></>}</td>
              <td><span className="row">
                {d.status === 'requested' && <button className="primary" onClick={() => act(d.id, 'approve')}>{D.approve}</button>}
                {(d.status === 'requested' || d.status === 'approved') && <button onClick={() => act(d.id, 'decline')}>{D.decline}</button>}
                {d.status === 'requested' && <button onClick={() => act(d.id, 'extend')}>{D.extend}</button>}
                {d.status === 'approved' && <button onClick={() => act(d.id, 'sign')}>{D.sign}</button>}
                {(d.status === 'approved' || d.status === 'signed') && <button onClick={() => act(d.id, 'release')}>{D.release}</button>}
                {['declined', 'expired', 'released'].includes(d.status) && <button onClick={() => task(removeDeal(d.id))}>{D.remove}</button>}
              </span></td>
            </tr>
          ))}</tbody>
        </table></div>
      ))}

      {tab === 'partners' && (
        <>
          <form className="card" onSubmit={add}>
            <h2>{D.addPartner}</h2>
            <div className="form-grid">
              <label>{D.name}<input required value={name} onChange={e => setName(e.target.value)} /></label>
              <label>{D.kind}
                <select value={kind} onChange={e => setKind(e.target.value)}>
                  {Object.entries(D.kinds).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select></label>
            </div>
            <fieldset>
              <legend>{D.maySell}</legend>
              {fleet.data?.machines.length ? fleet.data.machines.map(m => (
                <label key={m.id} className="check">
                  <input type="checkbox" checked={sell.includes(m.chip_id)}
                    onChange={e => setSell(s => e.target.checked ? [...s, m.chip_id] : s.filter(x => x !== m.chip_id))} />
                  {m.name}
                </label>
              )) : <p className="muted">{D.noMachinesToSell}</p>}
            </fieldset>
            <div className="form-actions"><button className="primary">{D.add}</button></div>
          </form>
          {people.data?.partners.length === 0 ? <p className="card empty">{W.empty.partners}</p> : (
            <div className="scroll"><table>
              <thead><tr><th>Partner</th><th>Kind</th><th>{D.maySell}</th><th></th></tr></thead>
              <tbody>{people.data?.partners.map(p => (
                <tr key={p.id}>
                  <td>{p.name}</td><td>{D.kinds[p.kind] ?? p.kind}</td>
                  <td>{editing === p.id
                    ? <EditAllocations partner={p} machines={fleet.data?.machines ?? []}
                        done={() => { setEditing(null); again() }} cancel={() => setEditing(null)} />
                    : p.allocations.map(a => `${nameOf(a.chip)} (${a.used} of ${a.max_gpus} used)`).join(', ') || D.nothingYet}</td>
                  <td><span className="row">
                    <button onClick={() => copy(p.id, p.link)}>{copied === p.id ? D.copied : D.copy}</button>
                    {editing !== p.id && <button onClick={() => setEditing(p.id)}>{D.edit}</button>}
                    {editing !== p.id && <button onClick={() => task(removePartner(p.id))}>{D.remove}</button>}
                  </span></td>
                </tr>
              ))}</tbody>
            </table></div>
          )}
        </>
      )}

      {tab === 'machines' && <>
        <div className="section-head"><h2>{D.rates.title}</h2>
        <p className="muted">{D.rates.hint}</p></div>
        {st?.desk_locked === false && <p className="flag">{D.rates.access}</p>}
        {!fleet.data && !fleet.error && <p role="status">{W.loading}</p>}
        {fleet.data && <LaptopSetup rows={fleet.data.machines} />}
      </>}
      {tab === 'machines' && (fleet.data?.machines.length === 0 ? <p className="card empty">{W.empty.machines}</p> : (
        <div className="scroll"><table>
          <thead><tr><th>Machine</th><th>{D.price}</th><th>State</th><th>{D.rates.history}</th><th>Chip</th><th className="n">Memory</th><th>System</th><th>{D.task}</th></tr></thead>
          <tbody>{fleet.data?.machines.map(m => (
            <tr key={m.id}>
              <td>{m.name}</td>
              <td><PriceBox machine={m} onSaved={price => {
                fleet.setData(data => data && { ...data, machines: data.machines.map(row =>
                  row.id === m.id ? { ...row, operator_price_per_hour: price } : row) })
                again()
              }} /></td>
              <td><span className={'status ' + (m.up ? '' : 'declined')}>{m.via === 'import' ? D.sheet.fromSheet : m.up ? `${D.up}, ${m.running ?? 'idle'}` : D.down}</span>
                {m.last_seen && <span className="muted"> · seen {ago(Date.now() - new Date(m.last_seen).getTime())}</span>}
                {!m.up && m.via !== 'import' && <> <button onClick={() => task(removeMachine(m.id))}>{D.remove}</button></>}</td>
              <td>{m.measurements ? `${m.measurements} ${D.rates.recorded}` : D.notTested}</td>
              <td>{m.chip ?? D.unknown}{m.via === 'browser' && <><br /><span className="muted">{m.models_available.length ? W.join.viaBrowserModel : W.join.viaBrowser}</span></>}</td>
              <td className="n">{m.memory_gb === null ? (m.specs?.memory_about_gb ? `${W.now.about} ${m.specs.memory_about_gb} GB` : D.unknown) : `${m.memory_gb} GB`}</td><td>{m.os ?? D.unknown}</td>
              <td>{(() => {
                const job = m.jobs?.[0]
                if (job?.kind === 'train') return (
                  <span className="row"><b>{job.stopping ? D.stopping : D.trainingNow}</b>
                    {!job.stopping && <button onClick={() => task(stopTraining(m.id))}>{D.stop}</button>}</span>
                )
                if (job?.kind === 'answer') return <b>{D.answeringNow}</b>
                if (job) return <b>{D.servingNow} {job.model_id}</b>
                return (
                  <>
                    {m.up && m.via !== 'import' && (
                      <span className="row">
                        <button onClick={() => task(startTraining(m.id, trainFor))}>{D.train} {trainFor} {D.seconds}</button>
                        <select aria-label={D.seconds} value={trainFor} onChange={e => setTrainFor(Number(e.target.value))} style={{ width: 'auto' }}>
                          {[15, 30, 60, 120].map(s => <option key={s} value={s}>{s} s</option>)}
                        </select>
                      </span>
                    )}
                    {m.last_training?.steps_per_s != null && (
                      <span className="muted">{D.lastTask} {Math.round(m.last_training.steps_per_s).toLocaleString('en-US')} {D.stepsPerS} {m.via === 'browser' ? D.inBrowser : D.inPython} <span className="tag">measured</span></span>
                    )}
                  </>
                )
              })()}</td>
            </tr>
          ))}</tbody>
        </table></div>
      ))}
      {tab === 'machines' && <AddMachine />}
    </div>
  )
}
