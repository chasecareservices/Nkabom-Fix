import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api } from '../api.js'
import { fmtDate } from '../labels.js'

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
    <section className="card narrow">
      <h1>Check a report</h1>
      <form className="row" onSubmit={(e) => { e.preventDefault(); nav(`/track/${input.trim().toUpperCase()}`) }}>
        <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="NKF-XXXXXXXX" aria-label="Tracking ID" />
        <button className="primary">Check</button>
      </form>
      {error && <p className="error">{error}</p>}
      {data && (
        <>
          <h2 translate="no">{data.tracking_id}</h2>
          <p><strong>{data.category}</strong> · reported {data.reported_on}</p>
          <p className={`status big status-${data.status}`}>{data.status_label}</p>
          <ol className="timeline">
            {data.history.map((h, i) => <li key={i}><span>{fmtDate(h.date)}</span> {h.status}</li>)}
          </ol>
          {data.can_rate && (
            <form onSubmit={rate} className="subform">
              <h3>{data.rated ? 'You rated this fix — change your rating?' : 'How happy are you with the fix?'}</h3>
              <div className="rating" role="radiogroup" aria-label="Rating from 1 to 5">
                {[1, 2, 3, 4, 5].map((n) => (
                  <button type="button" key={n} role="radio" aria-checked={rating === n}
                    className={rating === n ? 'primary' : 'secondary'} onClick={() => setRating(n)}>{n}</button>
                ))}
              </div>
              <p className="small muted">1 = very unhappy · 5 = very happy</p>
              <textarea rows={2} value={comment} onChange={(e) => setComment(e.target.value)} maxLength={1000}
                placeholder="Anything to add? (optional)" />
              <button className="primary" disabled={!rating}>Send rating</button>
              {rateMsg && <p className="notice">{rateMsg}</p>}
            </form>
          )}
          {data.status === 'closed' && (
            <form onSubmit={reopen} className="subform">
              <h3>Not actually fixed?</h3>
              <textarea value={reason} onChange={(e) => setReason(e.target.value)} minLength={3} required rows={2}
                placeholder="Tell us what is still wrong" />
              <button className="secondary">Ask to reopen</button>
            </form>
          )}
          {reopenMsg && <p className="notice">{reopenMsg}</p>}
        </>
      )}
    </section>
  )
}
