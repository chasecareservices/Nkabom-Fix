import { Link } from 'react-router-dom'
import { CheckCircle2, CloudOff, RefreshCw, Trash, X } from 'lucide-react'
import { discardQueued, dismissSent, flushOutbox, useOutbox } from '../offline.js'

/** Reports saved on this phone without signal: waiting, sent (with tracking number), or refused. */
export default function OutboxBanner() {
  const { pending, sent, sending } = useOutbox()
  const waiting = pending.filter((p) => !p.error)
  const refused = pending.filter((p) => p.error)
  if (!waiting.length && !refused.length && !sent.length) return null
  return (
    <div className="outbox-banners" aria-live="polite">
      {waiting.length > 0 && (
        <div className="notice gold outbox-banner">
          <CloudOff size={18} aria-hidden="true" />
          <span className="grow">
            <strong>{waiting.length === 1 ? '1 report is' : `${waiting.length} reports are`} waiting for signal.</strong>{' '}
            {sending ? 'Sending now…' : 'It will be sent automatically when you’re back online.'}
          </span>
          <button className="small" onClick={() => flushOutbox()} disabled={sending}>
            <RefreshCw size={15} className={sending ? 'spin' : ''} /> Try now
          </button>
        </div>
      )}
      {refused.map((p) => (
        <div className="notice error-notice outbox-banner" key={p.id} role="alert">
          <CloudOff size={18} aria-hidden="true" />
          <span className="grow"><strong>A saved report ({p.label}) could not be sent.</strong> {p.error}</span>
          <Link className="button small" to="/report">Report again</Link>
          <button className="small ghost" onClick={() => discardQueued(p.id)} aria-label="Remove this saved report">
            <Trash size={15} /> Remove
          </button>
        </div>
      ))}
      {sent.map((s) => (
        <div className="notice outbox-banner" key={s.id}>
          <CheckCircle2 size={18} aria-hidden="true" />
          <span className="grow">
            <strong>Your saved report ({s.label}) was sent.</strong>{' '}
            {s.attached ? 'Someone had already reported it, so yours was added to theirs. ' : ''}
            Tracking number <Link to={`/track/${s.tracking_id}`} className="mono" translate="no">{s.tracking_id}</Link>
            {' '}— write it down.
          </span>
          <button className="small ghost icon" onClick={() => dismissSent(s.id)} aria-label="Close this message">
            <X size={16} />
          </button>
        </div>
      ))}
    </div>
  )
}
