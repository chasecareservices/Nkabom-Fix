import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { AlertTriangle, ArrowLeft, Camera, Check, CheckCircle2, Copy, Hourglass, Link2, PlusCircle, Search, XCircle } from 'lucide-react'
import { api } from '../../api.js'
import { cedis, fmtDate } from '../../labels.js'
import { Loading } from '../../components/ui.jsx'
import { jobKeyStore } from './jobKeys.js'
import {
  ContactButtons, FixerCard, FixerMore, IntakeAnswers, JobHistory, JobStatusPill, JobSteps, PhotoGrid, PriceBreakdown, RatingPicker, SkillIcon,
} from './common.jsx'

const EXPLAIN = {
  open: 'Approved fixers nearby are looking at your job. Prices appear below as they come in; we also message you.',
  assigned: 'You chose a fixer. They will contact you to arrange the visit.',
  in_progress: 'The fixer has started work.',
  done: 'The fixer says the job is finished. Check it, then confirm and rate below.',
  completed: 'This job is complete. Thank you for using Nkabom Fix.',
  disputed: 'You reported a problem. A coordinator will contact you and the fixer to settle it.',
  cancelled: 'This job was cancelled.',
}

export default function HireJob() {
  const { code } = useParams()
  const { hash, search } = useLocation()
  const fromHash = new URLSearchParams(hash.slice(1)).get('k')
  const [key] = useState(() => {
    if (fromHash) jobKeyStore.set(code, fromHash)
    return fromHash || jobKeyStore.get(code)
  })
  const headers = { 'X-Job-Key': key || '' }
  const [job, setJob] = useState(null)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const [rating, setRating] = useState(0)
  const [comment, setComment] = useState('')
  const [paid, setPaid] = useState(true)
  const [reason, setReason] = useState('')
  const [copied, setCopied] = useState(false)
  const isNew = new URLSearchParams(search).get('new') === '1'

  const load = useCallback(() => {
    if (!key) return setError('This job can only be opened from the link you were sent.')
    api(`/hire/jobs/${code}`, { headers: { 'X-Job-Key': key } }).then(setJob).catch((e) => setError(e.message))
  }, [code, key])
  useEffect(() => { load() }, [load])
  useEffect(() => { // new prices arrive while the customer waits
    if (job?.status !== 'open') return
    const t = setInterval(load, 30000)
    return () => clearInterval(t)
  }, [job?.status, load])

  const act = async (path, body, okMsg) => {
    setBusy(true); setError(''); setMsg('')
    try {
      setJob(await api(`/hire/jobs/${code}/${path}`, { method: 'POST', body, headers }))
      if (okMsg) setMsg(okMsg)
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  const addPhoto = async (file) => {
    if (!file) return
    const form = new FormData()
    form.append('file', file)
    setBusy(true)
    try { setJob(await api(`/hire/jobs/${code}/photos`, { method: 'POST', form, headers })) } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  const copyLink = async () => {
    await navigator.clipboard?.writeText(`${window.location.origin}/hire/job/${code}#k=${key}`)
    setCopied(true)
  }

  if (error && !job) {
    return (
      <section className="narrow card empty">
        <AlertTriangle size={36} /><h1>Can’t open this job</h1><p>{error}</p>
        <Link to="/hire" className="button">Back to Hire a fixer</Link>
      </section>
    )
  }
  if (!job) return <Loading />
  const pending = job.quotes.filter((q) => q.status === 'pending')
  const inspection = job.job_type === 'inspection'
  const accepted = job.quotes.find((q) => q.status === 'accepted')
  const waitingVar = job.variations.find((v) => v.status === 'pending')
  const photoPath = (p) => `/hire/jobs/${code}/photos/${p.id}`

  return (
    <section className="narrow">
      <Link to="/hire" className="back"><ArrowLeft size={16} /> Hire a fixer</Link>
      {isNew && (
        <div className="card success-card" style={{ marginBottom: '1rem' }}>
          <h2 style={{ marginTop: 0 }}><CheckCircle2 size={22} style={{ verticalAlign: '-4px', color: 'var(--green-600)' }} /> Your job is posted</h2>
          <p className="small">Save this page: <strong>bookmark it or copy the link</strong>. It’s the only way to see prices and
            choose a fixer (we also send the link to your phone).</p>
          <button className="small" onClick={copyLink}>{copied ? <><Check size={16} /> Copied</> : <><Copy size={16} /> Copy my private link</>}</button>
        </div>
      )}

      <div className="card">
        <div className="job-head">
          <SkillIcon code={job.skill} />
          <div>
            <h1 style={{ margin: 0, fontSize: '1.35rem' }}>{job.title}</h1>
            <div className="small muted"><span translate="no">{job.code}</span> · {job.skill_name} · posted {fmtDate(job.created_at)}</div>
          </div>
          <JobStatusPill status={job.status} big />
        </div>
        <JobSteps status={job.status} />
        <p className="notice" style={{ marginTop: '1rem' }}>{EXPLAIN[job.status]}</p>
        {msg && <p className="notice gold">{msg}</p>}
        {error && <p className="error" role="alert">{error}</p>}

        {job.fixer && (
          <div className="subform">
            <h3>Your fixer</h3>
            <FixerCard fixer={job.fixer}><strong className="price">{cedis(job.amount)}</strong></FixerCard>
            <FixerMore fixer={job.fixer} />
            {accepted && <PriceBreakdown quote={accepted} inspection={inspection} />}
            {job.variations.filter((v) => v.status === 'approved').map((v) => (
              <p key={v.id} className="small" style={{ margin: '0.25rem 0' }}>+ {cedis(v.amount)} extra you approved: {v.reason}</p>
            ))}
            <ContactButtons phone={job.fixer.phone} name={job.fixer.name.split(' ')[0]} />
            <p className="small muted" style={{ marginTop: '0.5rem' }}>Pay {job.fixer.name.split(' ')[0]} {cedis(job.amount)} in cash when the
              job is done. Don’t pay the full amount before work starts. Any extra cost must be asked for here first.</p>
          </div>
        )}

        {waitingVar && (
          <div className="subform variation-ask" role="alert">
            <h3>The fixer asks for {cedis(waitingVar.amount)} more</h3>
            <p>“{waitingVar.reason}”</p>
            <p className="small">If you approve, the new total is <strong>{cedis(job.amount + waitingVar.amount)}</strong>. Nothing extra
              should be done until you answer.</p>
            <div className="row wrap">
              <button className="primary small" disabled={busy}
                onClick={() => act('variation', { variation_id: waitingVar.id, approve: true }, 'Extra cost approved. The fixer has been told.')}>
                <Check size={16} /> Approve {cedis(waitingVar.amount)}</button>
              <button className="small" disabled={busy}
                onClick={() => act('variation', { variation_id: waitingVar.id, approve: false }, 'Extra cost declined. The fixer has been told.')}>
                <XCircle size={16} /> Decline</button>
            </div>
          </div>
        )}

        {inspection && job.status === 'completed' && (
          <div className="subform">
            <h3><Search size={17} style={{ verticalAlign: '-3px' }} /> Inspection done. Next: the repair</h3>
            <p className="small">Post the repair as a new job, using what the fixer found. Your fixer and others can then send repair prices.</p>
            <Link className="button small" to={`/hire?skill=${job.skill}`}><PlusCircle size={16} /> Post the repair job</Link>
          </div>
        )}

        {job.status === 'open' && (
          <div className="subform">
            <h3>{inspection ? 'Inspection prices from fixers' : 'Prices from fixers'} {pending.length > 0 && <span className="badge">{pending.length}</span>}</h3>
            {pending.length === 0 ? (
              <p className="muted small"><Hourglass size={15} style={{ verticalAlign: '-2px' }} /> Waiting for prices. Most jobs get one within a few hours.</p>
            ) : (
              <div className="quote-list">
                {pending.map((q) => (
                  <div key={q.id} className="quote">
                    <FixerCard fixer={q.fixer}><strong className="price">{cedis(q.amount)}</strong></FixerCard>
                    <FixerMore fixer={q.fixer} />
                    <PriceBreakdown quote={q} inspection={inspection} />
                    <div className="small" style={{ margin: '0.5rem 0' }}><strong>When:</strong> {q.available_text}
                      {q.message && <><br /><span className="muted">“{q.message}”</span></>}</div>
                    <button className="primary small" disabled={busy}
                      onClick={() => window.confirm(`Choose ${q.fixer.name} for ${cedis(q.amount)}?`) && act('accept', { quote_id: q.id }, 'Fixer chosen. They have been told.')}>
                      <Check size={16} /> Choose {q.fixer.name.split(' ')[0]}
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {job.status === 'done' && (
          <form className="subform" onSubmit={(e) => { e.preventDefault(); act('confirm', { rating, comment: comment || null, paid }, 'Thank you! The job is complete.') }}>
            <h3>Is the job done properly?</h3>
            <RatingPicker value={rating} onChange={setRating} label="Rate your fixer from 1 to 5" />
            <textarea rows={2} value={comment} onChange={(e) => setComment(e.target.value)} maxLength={1000} placeholder="Tell other neighbours how it went (optional)" />
            <label className="inline" style={{ marginTop: '0.5rem' }}><input type="checkbox" checked={paid} onChange={(e) => setPaid(e.target.checked)} />
              I have paid {cedis(job.amount)}</label>
            <button className="primary" disabled={!rating || busy} style={{ marginTop: '0.75rem' }}><CheckCircle2 size={17} /> Confirm and rate</button>
            <p className="small muted">If you do nothing, the job is confirmed automatically {job.auto_confirm_hours} hours after the fixer marks it done.</p>
          </form>
        )}

        {job.my_review && <p className="small" style={{ marginTop: '1rem' }}>You rated this job {job.my_review.rating}/5{job.my_review.comment && `: “${job.my_review.comment}”`}</p>}

        <div className="subform">
          <h3>Details</h3>
          <p style={{ whiteSpace: 'pre-wrap' }}>{job.description}</p>
          <dl className="facts">
            <dt>Type</dt><dd>{inspection ? 'Check first (inspection)' : 'Repair at a fixed price'}</dd>
            <dt>Where</dt><dd>{job.location_text}</dd>
            {job.digital_address && <><dt>GhanaPost GPS</dt><dd translate="no">{job.digital_address}</dd></>}
            {job.preferred_time && <><dt>When</dt><dd>{job.preferred_time}</dd></>}
            {job.budget_hint && <><dt>Your budget</dt><dd>{cedis(job.budget_hint)}</dd></>}
          </dl>
          <IntakeAnswers answers={job.intake_answers} />
          <PhotoGrid photos={job.photos} pathFor={photoPath} headers={headers} />
          {['open', 'assigned', 'in_progress', 'done'].includes(job.status) && (
            <label className="button small" style={{ marginTop: '0.75rem' }}>
              <Camera size={16} /> Add a photo
              <input type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={(e) => addPhoto(e.target.files[0])} />
            </label>
          )}
        </div>

        {['assigned', 'in_progress', 'done'].includes(job.status) && (
          <details className="subform">
            <summary><AlertTriangle size={15} style={{ verticalAlign: '-2px' }} /> Something wrong? Report a problem</summary>
            <form onSubmit={(e) => { e.preventDefault(); act('dispute', { reason }, 'A coordinator will contact you.') }} style={{ marginTop: '0.75rem' }}>
              <textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} minLength={3} maxLength={1000} required
                placeholder="What went wrong? e.g. the fixer didn’t come, or the leak is back" />
              <button className="danger small" disabled={busy || reason.trim().length < 3} style={{ marginTop: '0.5rem' }}>Report problem</button>
            </form>
          </details>
        )}
        {['open', 'assigned'].includes(job.status) && (
          <button className="ghost small" style={{ marginTop: '1rem' }} disabled={busy}
            onClick={() => window.confirm('Cancel this job?') && act('cancel', {}, 'Job cancelled.')}>
            <XCircle size={16} /> Cancel job
          </button>
        )}

        <details className="subform">
          <summary>History</summary>
          <JobHistory events={job.events} />
        </details>
        {!isNew && <button className="link small" onClick={copyLink} style={{ marginTop: '0.75rem' }}><Link2 size={14} /> {copied ? 'Link copied' : 'Copy my private link'}</button>}
      </div>
    </section>
  )
}
