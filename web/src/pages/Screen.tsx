// The big screen for the room: a QR code to the site and how many machines are connected right now.
// Full screen, no navigation. Open /screen on a projector or a TV.
import QRCode from 'qrcode'
import { useEffect, useState } from 'react'
import { status } from '../api'
import type { Status } from '../types'
import { W } from '../words'

const S = W.screen

export function Screen() {
  const site = window.location.origin
  const [qr, setQr] = useState<string | null>(null)
  const [st, setSt] = useState<Status | null>(null)
  const [down, setDown] = useState(false)

  useEffect(() => {
    QRCode.toDataURL(site, { margin: 1, width: 720 }).then(setQr, () => setQr(null))
  }, [site])

  useEffect(() => {
    let alive = true
    const read = () => status().then(s => { if (alive) { setSt(s); setDown(false) } }, () => { if (alive) setDown(true) })
    read()
    const t = window.setInterval(read, 5000)
    return () => { alive = false; window.clearInterval(t) }
  }, [])

  const n = st?.machines_connected ?? null
  return (
    <main className="big-screen">
      <section className="big-qr">
        {qr && <img src={qr} alt={`${S.scan} ${site}`} />}
        <p className="big-site">{site.replace(/^https?:\/\//, '')}</p>
        <p className="muted">{S.scan}</p>
      </section>
      <section className="big-count" aria-live="polite">
        <h1>{W.product}</h1>
        {down ? <p className="big-down">{W.connected.unreachable}</p> : <>
          <p className="big-number">{n ?? '…'}</p>
          <p className="big-label">{n === 1 ? S.oneMachine : S.machines}</p>
          <p className="muted">{S.live}</p>
        </>}
      </section>
    </main>
  )
}
