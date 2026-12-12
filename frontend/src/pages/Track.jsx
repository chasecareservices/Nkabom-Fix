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
          <h2>{data.tracking_id}</h2>
          <p><strong>{data.category}</strong> · reported {data.reported_on}</p>
          <p className={`status big status-${data.status}`}>{data.status_label}</p>
          <ol className="timeline">
            {data.history.map((h, i) => <li key={i}><span>{fmtDate(h.date)}</span> {h.status}</li>)}
          </ol>
          {data.status === 'closed' && (
            <form onSubmit={reopen}>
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
