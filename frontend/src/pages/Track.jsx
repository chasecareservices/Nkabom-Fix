import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Check, ClipboardCheck, Hammer, Info, RotateCcw, Search, ShieldCheck, Star, UserCheck, Users } from 'lucide-react'
import { api } from '../api.js'
import { CategoryIcon, Loading, StatusPill } from '../components/ui.jsx'
import { fmtDate } from '../labels.js'

const STEPS = [
  ['Received', ClipboardCheck, ['new', 'needs_review', 'reopened']],
  ['Assigned', UserCheck, ['assigned', 'accepted']],
  ['Being fixed', Hammer, ['in_progress', 'waiting_info']],
  ['Fixed', Check, ['resolved_pending_verification']],
  ['Verified', ShieldCheck, ['closed']],
]

const EXPLAIN = {
  new: 'Your report has been received. A coordinator will review it and send it to the team responsible.',
  needs_review: 'A coordinator is reviewing your report, for example to check whether it was already reported.',
  reopened: 'This report was reopened and is being reviewed again.',
  assigned: 'The responsible team has been given this job, with a deadline.',
  accepted: 'The responsible team has accepted the job.',
  in_progress: 'Work has started.',
  waiting_info: 'Work is on hold for now, for example waiting for materials or details. The team will update you when it moves.',
  resolved_pending_verification: 'The team reports it is fixed. Someone else is now checking the fix.',
  closed: 'The fix has been checked and confirmed. Thank you for reporting!',
  rejected: 'This report could not be acted on. Contact a steward if you think this is wrong.',
}

const FACES = [[1, '😞', 'Very unhappy'], [2, '🙁', 'Unhappy'], [3, '😐', 'Okay'], [4, '🙂', 'Happy'], [5, '😄', 'Very happy']]

function Progress({ status }) {
  const current = STEPS.findIndex(([, , statuses]) => statuses.includes(status))
  const stopped = status === 'rejected'
  return (
    <ol className={`progress ${stopped ? 'stopped' : ''}`} aria-label="Progress" style={{ padding: 0 }}>
      {STEPS.map(([label, Icon], i) => {
        const done = status === 'closed' ? i <= current : i < current
        const state = done ? 'done' : i === current || (stopped && i === 0) ? 'current' : ''
        return (
          <li key={label} className={state} aria-current={state === 'current' ? 'step' : undefined}>
            <span className="dot"><Icon size={15} aria-hidden="true" /></span>{label}
          </li>
        )
      })}
    </ol>
  )
}

export default function Track() {
  const { trackingId } = useParams()
  const nav = useNavigate()
  const [input, setInput] = useState(trackingId || '')
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [reason, setReason] = useState('')
  const [reopenMsg, setReopenMsg] = useState('')
  const [rating, setRating] = useState(0)
  const [comment, setComment] = useState('')
  const [rateMsg, setRateMsg] = useState('')

  useEffect(() => {
    if (!trackingId) return
    setError('')
    setData(null)
    api(`/public/track/${encodeURIComponent(trackingId)}`).then(setData).catch((e) => setError(e.message))
  }, [trackingId])

  const reopen = async (e) => {
    e.preventDefault()
    try {
      setData(await api(`/public/track/${encodeURIComponent(trackingId)}/reopen`, { method: 'POST', body: { reason } }))
      setReopenMsg('Thank you. The report has been reopened and a coordinator will review it.')
    } catch (err) {
      setReopenMsg(err.message)
    }
  }

  const rate = async (e) => {
    e.preventDefault()
    try {
      setData(await api(`/public/track/${encodeURIComponent(trackingId)}/feedback`, {
        method: 'POST', body: { rating, comment: comment || null },
      }))
      setRateMsg('Thank you for your feedback.')
    } catch (err) {
      setRateMsg(err.message)
    }
  }

  return (
    <section className="narrow">
      <div className="page-head">
        <div>
          <div className="eyebrow"><Search size={14} /> Track</div>
          <h1>Check a report</h1>
          <p>Enter the tracking number you received when you reported.</p>
        </div>
      </div>
      <form className="card row" style={{ padding: '0.75rem', gap: '0.5rem' }}
        onSubmit={(e) => { e.preventDefault(); if (input.trim()) nav(`/track/${input.trim().toUpperCase()}`) }}>
        <div className="search" style={{ flex: 1, minWidth: 0 }}>
          <Search size={18} />
          <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="NKF-XXXXXXXX" aria-label="Tracking number"
            className="mono" style={{ margin: 0, textTransform: 'uppercase', letterSpacing: '0.05em' }} autoCapitalize="characters" />
        </div>
        <button className="primary">Check</button>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {trackingId && !data && !error && <Loading />}
      {data && (
        <div className="card">
          <div className="row space" style={{ alignItems: 'flex-start' }}>
            <div className="row" style={{ margin: 0, gap: '0.75rem' }}>
              <CategoryIcon code={data.category_code} chip />
              <div>
                <h2 style={{ margin: 0 }}>{data.category}</h2>
                <div className="small muted"><span className="mono" translate="no">{data.tracking_id}</span> · reported {data.reported_on}</div>
              </div>
            </div>
            <StatusPill status={data.status} label={data.status_label} big />
          </div>
          <Progress status={data.status} />
          <p className="notice" style={{ marginTop: 0 }}><Info size={18} style={{ flexShrink: 0, marginTop: 2 }} />{EXPLAIN[data.status] || data.status_label}</p>
          {(data.confirmations > 1 || data.affected > 0) && (
            <p className="small muted"><Users size={14} style={{ verticalAlign: '-2px' }} />{' '}
              {data.confirmations > 1 && `${data.confirmations} people reported this`}
              {data.confirmations > 1 && data.affected > 0 && ' and '}
              {data.affected > 0 && `${data.affected} ${data.affected === 1 ? 'neighbour says' : 'neighbours say'} it affects them too`}.
            </p>
          )}

          <h3 style={{ marginTop: '1.5rem' }}>History</h3>
          <ol className="timeline">
            {[...data.history].reverse().map((h, i) => <li key={i}><strong>{h.status}</strong><br /><span>{fmtDate(h.date)}</span></li>)}
          </ol>

          {data.can_rate && (
            <form onSubmit={rate} className="subform" style={{ marginTop: '1.5rem' }}>
              <h3>{data.rated ? 'You rated this fix. Want to change your rating?' : 'How happy are you with the fix?'}</h3>
              <div className="rating" role="radiogroup" aria-label="Rating from 1 to 5">
                {FACES.map(([n, face, label]) => (
                  <button type="button" key={n} role="radio" aria-checked={rating === n} onClick={() => setRating(n)}
                    aria-label={`${n}: ${label}`}>
                    <span className="face" aria-hidden="true">{face}</span>{label}
                  </button>
                ))}
              </div>
              <textarea rows={2} value={comment} onChange={(e) => setComment(e.target.value)} maxLength={1000}
                placeholder="Anything to add? (optional)" />
              <button className="primary" disabled={!rating} style={{ marginTop: '0.75rem' }}><Star size={17} /> Send rating</button>
              {rateMsg && <p className="notice" role="status" style={{ marginTop: '0.75rem' }}>{rateMsg}</p>}
            </form>
          )}
          {data.status === 'closed' && (
            <details className="subform" style={{ marginTop: '1.5rem' }}>
              <summary><RotateCcw size={15} style={{ verticalAlign: '-2px' }} /> Not actually fixed? Ask to reopen it</summary>
              <form onSubmit={reopen} style={{ marginTop: '0.75rem' }}>
                <textarea value={reason} onChange={(e) => setReason(e.target.value)} minLength={3} required rows={2}
                  placeholder="Tell us what is still wrong" />
                <button style={{ marginTop: '0.75rem' }}>Ask to reopen</button>
              </form>
            </details>
          )}
          {reopenMsg && <p className="notice" role="status" style={{ marginTop: '0.75rem' }}>{reopenMsg}</p>}
        </div>
      )}
      {!trackingId && (
        <p className="small muted" style={{ textAlign: 'center' }}>
          Lost your number? Reports made on WhatsApp can be checked by sending <code>STATUS</code> and the number to the same chat.
        </p>
      )}
    </section>
  )
}
