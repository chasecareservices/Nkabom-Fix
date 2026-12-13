import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Camera, CheckCircle2, MapPin, Play, Send, Star, Undo2 } from 'lucide-react'
import { api } from '../../api.js'
import { cedis, fmtDate } from '../../labels.js'
import { Loading } from '../../components/ui.jsx'
import { ContactButtons, JobHistory, JobStatusPill, JobSteps, PhotoGrid, RatingPicker, SkillIcon } from './common.jsx'

export default function FixerJob() {
  const { id } = useParams()
  const [job, setJob] = useState(null)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const [quote, setQuote] = useState({ amount: '', available_text: '', message: '' })
  const [kind, setKind] = useState('before')
  const [rating, setRating] = useState(0)
  const [comment, setComment] = useState('')

  const load = useCallback(() => api(`/hire/fixer/jobs/${id}`).then((j) => {
    setJob(j)
    if (j.my_quote) setQuote({ amount: String(j.my_quote.amount), available_text: j.my_quote.available_text, message: j.my_quote.message || '' })
    if (j.photos.some((p) => p.kind === 'before')) setKind('after')
  }).catch((e) => setError(e.message)), [id])
  useEffect(() => { load() }, [load])

  const act = async (path, body, okMsg, form) => {
    setBusy(true); setError(''); setMsg('')
    try {
      setJob(await api(`/hire/fixer/jobs/${id}/${path}`, { method: 'POST', body, form }))
      if (okMsg) setMsg(okMsg)
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  const sendQuote = (e) => {
    e.preventDefault()
    const amount = Number(quote.amount)
    if (!(amount > 0)) return setError('Enter your price in cedis.')
    if (quote.available_text.trim().length < 2) return setError('Say when you can come, e.g. “Today 3pm”.')
    act('quote', { amount, available_text: quote.available_text, message: quote.message || null },
      job.my_quote?.status === 'pending' ? 'Price updated.' : 'Price sent. We will tell you if the customer chooses you.')
  }
  const upload = (file) => {
    if (!file) return
    const form = new FormData()
    form.append('kind', kind)
    form.append('file', file)
    act('photos', undefined, `${kind === 'before' ? 'Before' : 'After'} photo added.`, form)
  }

  if (!job) return error ? <p className="error" role="alert">{error}</p> : <Loading />
  const mine = job.assigned_to_me
  const working = mine && ['assigned', 'in_progress'].includes(job.status)
  const hasAfter = job.photos.some((p) => p.kind === 'after')

  return (
    <section className="narrow" style={{ maxWidth: 820 }}>
      <Link to={mine ? '/fixer/jobs?tab=mine' : '/fixer/jobs'} className="back"><ArrowLeft size={16} /> Jobs</Link>
      <div className="card">
        <div className="job-head">
          <SkillIcon code={job.skill} />
          <div style={{ flex: 1, minWidth: 0 }}>
            <h1 style={{ margin: 0, fontSize: '1.35rem' }}>{job.title}</h1>
            <div className="small muted"><span translate="no">{job.code}</span> · {job.skill_name} · posted {fmtDate(job.created_at)}</div>
          </div>
          <JobStatusPill status={mine || job.status !== 'open' ? job.status : 'open'} big />
        </div>
        {mine && <JobSteps status={job.status} />}
        {msg && <p className="notice gold" style={{ marginTop: '1rem' }}>{msg}</p>}
        {error && <p className="error" role="alert">{error}</p>}

        {mine && job.customer && (
          <div className="subform">
            <h3>Customer</h3>
            <p style={{ margin: 0 }}><strong>{job.customer.name}</strong> · agreed price <strong>{cedis(job.amount)}</strong>
              {job.platform_fee > 0 && <span className="small muted"> (you receive {cedis(job.earnings)} after the {cedis(job.platform_fee)} platform fee)</span>}</p>
            <ContactButtons phone={job.customer.phone} name={job.customer.name.split(' ')[0]} />
            {job.customer.latitude != null && (
              <a className="button small" style={{ marginTop: '0.5rem' }} target="_blank" rel="noreferrer"
                href={`https://www.google.com/maps?q=${job.customer.latitude},${job.customer.longitude}`}><MapPin size={16} /> Open in Maps</a>
            )}
          </div>
        )}

        <div className="subform">
          <h3>The job</h3>
          <p style={{ whiteSpace: 'pre-wrap' }}>{job.description}</p>
          <dl className="facts">
            <dt>Where</dt><dd>{job.location_text}</dd>
            {job.preferred_time && <><dt>When</dt><dd>{job.preferred_time}</dd></>}
            {job.budget_hint && <><dt>Customer budget</dt><dd>{cedis(job.budget_hint)}</dd></>}
            {!mine && <><dt>Prices so far</dt><dd>{job.quote_count}</dd></>}
          </dl>
          <PhotoGrid photos={job.photos} pathFor={(p) => `/hire/fixer/jobs/${job.id}/photos/${p.id}`} />
        </div>

        {job.status === 'open' && (
          <form className="subform" onSubmit={sendQuote}>
            <h3>{job.my_quote?.status === 'pending' ? 'Your price' : 'Send your price'}</h3>
            <div className="grid-2">
              <label>Price, GH₵<input value={quote.amount} onChange={(e) => setQuote({ ...quote, amount: e.target.value })} inputMode="decimal" placeholder="e.g. 150" /></label>
              <label>When can you come?<input value={quote.available_text} onChange={(e) => setQuote({ ...quote, available_text: e.target.value })} maxLength={120} placeholder="e.g. Today 3pm" /></label>
            </div>
            <label>Message to the customer <span className="optional">(optional)</span>
              <textarea rows={2} value={quote.message} onChange={(e) => setQuote({ ...quote, message: e.target.value })} maxLength={1000} placeholder="What the price includes, materials, etc." /></label>
            <div className="row wrap">
              <button className="primary" disabled={busy}><Send size={17} /> {job.my_quote?.status === 'pending' ? 'Update price' : 'Send price'}</button>
              {job.my_quote?.status === 'pending' && (
                <button type="button" className="ghost" disabled={busy} onClick={() => act('withdraw', undefined, 'Price withdrawn.')}><Undo2 size={16} /> Withdraw</button>
              )}
            </div>
          </form>
        )}
        {!mine && job.my_quote?.status === 'declined' && <p className="notice">The customer chose another fixer for this job.</p>}

        {working && (
          <div className="subform">
            <h3>Do the job</h3>
            <ol className="small do-steps">
              <li className={job.status === 'in_progress' ? 'done' : ''}>Tap <strong>Start</strong> when you arrive.</li>
              <li className={job.photos.some((p) => p.kind === 'before') ? 'done' : ''}>Take a <strong>before</strong> photo.</li>
              <li className={hasAfter ? 'done' : ''}>When finished, take an <strong>after</strong> photo.</li>
              <li>Tap <strong>Mark as done</strong>. The customer confirms and pays you.</li>
            </ol>
            <div className="row wrap">
              {job.status === 'assigned' && <button className="primary" disabled={busy} onClick={() => act('start', undefined, 'Started. The customer has been told.')}><Play size={17} /> Start</button>}
              <div className="segmented" role="radiogroup" aria-label="Photo type">
                {[['before', 'Before'], ['after', 'After']].map(([v, l]) => (
                  <button type="button" key={v} role="radio" aria-checked={kind === v} className={kind === v ? 'on' : ''} onClick={() => setKind(v)}>{l}</button>
                ))}
              </div>
              <label className="button"><Camera size={17} /> Add {kind} photo
                <input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" hidden onChange={(e) => upload(e.target.files[0])} /></label>
              <button className={hasAfter ? 'primary' : ''} disabled={busy || !hasAfter} title={hasAfter ? '' : 'Add an after photo first'}
                onClick={() => act('done', {}, 'Marked as done. The customer will confirm.')}><CheckCircle2 size={17} /> Mark as done</button>
            </div>
          </div>
        )}

        {mine && job.status === 'completed' && (
          <div className="subform">
            {job.review_from_customer && <p><Star size={15} style={{ verticalAlign: '-2px', color: 'var(--gold-500)' }} /> The customer rated you <strong>{job.review_from_customer.rating}/5</strong>
              {job.review_from_customer.comment && <> — “{job.review_from_customer.comment}”</>}</p>}
            {job.customer_review ? <p className="small muted">You rated the customer {job.customer_review.rating}/5.</p> : (
              <form onSubmit={(e) => { e.preventDefault(); act('rate-customer', { rating, comment: comment || null }, 'Thanks for rating the customer.') }}>
                <h3>How was this customer?</h3>
                <RatingPicker value={rating} onChange={setRating} label="Rate the customer from 1 to 5" />
                <textarea rows={2} value={comment} onChange={(e) => setComment(e.target.value)} maxLength={1000} placeholder="Optional note (only coordinators see it)" />
                <button className="primary small" disabled={!rating || busy} style={{ marginTop: '0.5rem' }}>Send rating</button>
              </form>
            )}
          </div>
        )}
        {mine && job.status === 'disputed' && <p className="notice gold">The customer reported a problem. A coordinator will contact you.</p>}

        {mine && job.events.length > 0 && (
          <details className="subform"><summary>History</summary><JobHistory events={job.events} /></details>
        )}
      </div>
    </section>
  )
}
