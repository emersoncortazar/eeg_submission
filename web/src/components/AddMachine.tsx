// On the Desk: the join link as a QR code, so a laptop can be on the board in a few seconds.
import QRCode from 'qrcode'
import { useEffect, useState } from 'react'
import { joinInfo } from '../api'
import { joinLink } from '../join'
import { PasteLine } from './PasteLine'
import { useLoad } from '../useLoad'
import { W } from '../words'

const J = W.join

export function AddMachine() {
  const info = useLoad(joinInfo, [])
  const [qr, setQr] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const code = info.data?.join_code ?? ''
  const link = joinLink(window.location.origin, code)
  useEffect(() => {
    if (!info.data) return
    QRCode.toDataURL(link, { margin: 1, width: 400 }).then(setQr, () => setQr(null))
  }, [info.data, link])
  if (!info.data) return null
  return (
    <><section className="card qr">
      {qr && <img src={qr} alt={`QR code for ${link}`} />}
      <div>
        <h2>{J.deskTitle}</h2>
        <p className="muted">{J.deskWhat}</p>
        <pre className="command">{link}</pre>
        <button onClick={() => navigator.clipboard.writeText(link).then(() => setCopied(true))}>
          {copied ? W.desk.copied : J.copyLink}</button>
      </div>
    </section>
    <PasteLine code={code} /></>
  )
}
