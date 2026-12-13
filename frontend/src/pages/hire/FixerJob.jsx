import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Camera, CheckCircle2, Hourglass, MapPin, Play, PlusCircle, Send, Star, Undo2 } from 'lucide-react'
import { api } from '../../api.js'
import { cedis, fmtDate } from '../../labels.js'
import { Loading } from '../../components/ui.jsx'
import { ContactButtons, IntakeAnswers, JobHistory, JobStatusPill, JobSteps, PhotoGrid, RatingPicker, SkillIcon } from './common.jsx'

export default function FixerJob() {
  const { id } = useParams()
  const [job, setJob] = useState(null)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const [quote, setQuote] = useState({ labour: '', materials: '', warranty: '30', duration: '', available_text: '', message: '' })
  const [extra, setExtra] = useState({ amount: '', reason: '' })
  const [kind, setKind] = useState('before')
  const [rating, setRating] = useState(0)
  const [comment, setComment] = useState('')

  const load = useCallback(() => api(`/hire/fixer/jobs/${id}`).then((j) => {
    setJob(j)
    if (j.my_quote) {
      const q = j.my_quote
      setQuote({
        labour: String(q.labour_amount ?? q.amount), materials: q.materials_amount ? String(q.materials_amount) : '',
        warranty: String(q.warranty_days ?? 0), duration: q.duration_text || '', available_text: q.available_text,
        message: q.message || '',
      })
    }
    if (j.photos.some((p) => p.kind === 'before')) setKind('after')
  }).catch((e) => setError(e.message)), [id])
  useEffect(() => { load() }, [load])

  const act = async (path, body, okMsg, form) => {
    setBusy(true); setError(''); setMsg('')
    try {
      setJob(await api(`/hire/fixer/jobs/${id}/${path}`, { method: 'POST', body, form }))
      if (okMsg) setMsg(okMsg)
      return true
    } catch (e) { setError(e.message); return false } finally { setBusy(false) }
  }
  const inspection = job?.job_type === 'inspection'
  const sendQuote = (e) => {
    e.preventDefault()
    const labour = Number(quote.labour)
    const materials = inspection ? 0 : Number(quote.materials || 0)
    if (!(labour > 0)) return setError(inspection ? 'Enter your inspection fee in cedis.' : 'Enter your labour price in cedis.')
    if (!(materials >= 0)) return setError('Enter the materials cost as a number, or leave it empty.')
    if (quote.available_text.trim().length < 2) return setError('Say when you can come, e.g. “Today 3pm”.')
    act('quote', {
      labour_amount: labour, materials_amount: materials, warranty_days: inspection ? 0 : Number(quote.warranty || 0),
      duration_text: quote.duration.trim() || null, available_text: quote.available_text, message: quote.message || null,
    },
      job.my_quote?.status === 'pending' ? 'Price updated.' : 'Price sent. We will tell you if the customer chooses you.')
  }
  const upload = (file) => {
    if (!file) return
    const form = new FormData()
    form.append('kind', kind)
    form.append('file', file)
    act('photos', undefined, `${kind === 'before' ? 'Before' : 'After'} photo added.`, form)
  }

  const askExtra = (e) => {
    e.preventDefault()
    const amount = Number(extra.amount)
    if (!(amount > 0)) return setError('Enter the extra amount in cedis.')
    if (extra.reason.trim().length < 5) return setError('Explain what extra work is needed and why.')
    act('variation', { amount, reason: extra.reason.trim() }, 'Sent. Wait for the customer to approve before doing the extra work.')
      .then((ok) => ok && setExtra({ amount: '', reason: '' }))
  }

  if (!job) return error ? <p className="error" role="alert">{error}</p> : <Loading />
  const mine = job.assigned_to_me
  const working = mine && ['assigned', 'in_progress'].includes(job.status)
  const hasAfter = job.photos.some((p) => p.kind === 'after')
  const waitingVar = job.variations.find((v) => v.status === 'pending')

  return (
    <section className="narrow" style={{ maxWidth: 820 }}>
      <Link to={mine ? '/fixer/jobs?tab=mine' : '/fixer/jobs'} className="back"><ArrowLeft size={16} /> Jobs</Link>
      <div className="card">
        <div className="job-head">
          <SkillIcon code={job.skill} />
          <div>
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
            <dt>Type</dt><dd>{inspection ? 'Check first: price your inspection fee only' : 'Repair at a fixed price'}</dd>
            <dt>Where</dt><dd>{job.location_text}</dd>
            {job.digital_address && <><dt>GhanaPost GPS</dt><dd translate="no">{job.digital_address}</dd></>}
            {job.preferred_time && <><dt>When</dt><dd>{job.preferred_time}</dd></>}
            {job.budget_hint && <><dt>Customer budget</dt><dd>{cedis(job.budget_hint)}</dd></>}
            {!mine && <><dt>Prices so far</dt><dd>{job.quote_count}</dd></>}
          </dl>
          <IntakeAnswers answers={job.intake_answers} />
          <PhotoGrid photos={job.photos} pathFor={(p) => `/hire/fixer/jobs/${job.id}/photos/${p.id}`} />
        </div>

        {job.status === 'open' && (
          <form className="subform" onSubmit={sendQuote}>
            <h3>{job.my_quote?.status === 'pending' ? 'Your price' : 'Send your price'}</h3>
            {inspection && <p className="small muted">The customer wants the cause found first. Send your fee for the
              visit and check only. You can price the repair after you have seen it.</p>}
            <div className="grid-2">
              <label>{inspection ? 'Inspection fee, GH₵' : 'Labour, GH₵'}
                <input value={quote.labour} onChange={(e) => setQuote({ ...quote, labour: e.target.value })} inputMode="decimal" placeholder="e.g. 150" /></label>
              {!inspection && (
                <label>Materials estimate, GH₵ <span className="optional">(optional)</span>
                  <input value={quote.materials} onChange={(e) => setQuote({ ...quote, materials: e.target.value })} inputMode="decimal" placeholder="e.g. 80" /></label>
              )}
              {!inspection && (
                <label>Guarantee on your work
                  <select value={quote.warranty} onChange={(e) => setQuote({ ...quote, warranty: e.target.value })}>
                    {[['0', 'No guarantee'], ['7', '7 days'], ['30', '30 days'], ['90', '3 months'], ['180', '6 months'], ['365', '1 year']]
                      .map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                  </select></label>
              )}
              {!inspection && (
                <label>How long will it take? <span className="optional">(optional)</span>
                  <input value={quote.duration} onChange={(e) => setQuote({ ...quote, duration: e.target.value })} maxLength={120} placeholder="e.g. 3 hours" /></label>
              )}
              <label>When can you come?<input value={quote.available_text} onChange={(e) => setQuote({ ...quote, available_text: e.target.value })} maxLength={120} placeholder="e.g. Today 3pm" /></label>
            </div>
            {!inspection && Number(quote.labour) > 0 && (
              <p className="small"><strong>Total the customer sees: {cedis(Number(quote.labour) + Number(quote.materials || 0))}</strong></p>
            )}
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
              <button className={hasAfter ? 'primary' : ''} disabled={busy || !hasAfter || !!waitingVar}
                title={waitingVar ? 'Wait for the customer to answer your extra-cost request' : hasAfter ? '' : 'Add an after photo first'}
                onClick={() => act('done', {}, 'Marked as done. The customer will confirm.')}><CheckCircle2 size={17} /> Mark as done</button>
            </div>
          </div>
        )}

        {working && (
          <div className="subform">
            <h3>Found extra work?</h3>
            {job.variations.map((v) => (
              <p key={v.id} className="small" style={{ margin: '0.25rem 0' }}>
                {v.status === 'pending' ? <Hourglass size={14} style={{ verticalAlign: '-2px' }} /> : null}{' '}
                {cedis(v.amount)}: {v.reason} — <strong>{{ pending: 'waiting for the customer', approved: 'approved', declined: 'declined' }[v.status]}</strong>
              </p>
            ))}
            {!waitingVar && (
              <form onSubmit={askExtra}>
                <p className="small muted">Ask here before doing anything not in your price. The customer must approve it first.</p>
                <div className="grid-2">
                  <label>Extra amount, GH₵<input value={extra.amount} onChange={(e) => setExtra({ ...extra, amount: e.target.value })} inputMode="decimal" placeholder="e.g. 50" /></label>
                  <label>What and why<input value={extra.reason} onChange={(e) => setExtra({ ...extra, reason: e.target.value })} maxLength={500} placeholder="e.g. The valve is cracked too" /></label>
                </div>
                <button className="small" disabled={busy}><PlusCircle size={16} /> Ask the customer</button>
              </form>
            )}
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
