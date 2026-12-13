import { useEffect, useRef, useState } from 'react'
import {
  BadgeCheck, BrickWall, Bug, CheckCircle2, ChevronLeft, ChevronRight, Clock, Languages, X, Droplets, Flame, Hammer, House, IdCard, ImageOff, PaintRoller, Plug,
  ShieldCheck, Snowflake, Sparkles, Star, SunMedium, Toilet, Wrench, Zap,
} from 'lucide-react'
import { api, photoUrl } from '../../api.js'
import { JOB_STATUS, fmtDate } from '../../labels.js'
import { initials } from '../../components/ui.jsx'

const SKILL_ICONS = {
  plumbing: [Wrench, 'blue'], electrical: [Zap, 'gold'], masonry: [BrickWall, 'clay'], carpentry: [Hammer, ''],
  roofing: [House, ''], painting: [PaintRoller, 'clay'], welding: [Flame, 'clay'], appliance: [Plug, 'blue'],
  cleaning: [Sparkles, ''], septic: [Toilet, 'clay'], borehole: [Droplets, 'blue'], solar: [SunMedium, 'gold'],
  cooling: [Snowflake, 'blue'], security: [ShieldCheck, ''], pest: [Bug, 'clay'],
}

export function SkillIcon({ code, small = false }) {
  const [Icon, tone] = SKILL_ICONS[code] || [Wrench, '']
  return <span className={`icon-chip ${small ? 'sm' : ''} ${tone}`}><Icon size={small ? 17 : 20} aria-hidden="true" /></span>
}

export function JobStatusPill({ status, big = false }) {
  const [label, cls] = JOB_STATUS[status] || [status, status]
  return <span className={`status status-${cls} ${big ? 'big' : ''}`}>{label}</span>
}

export function Stars({ value, count }) {
  if (value == null) return <span className="small muted">New fixer</span>
  return (
    <span className="stars" aria-label={`Rated ${value} out of 5`}>
      <Star size={14} aria-hidden="true" fill="currentColor" /> {value.toFixed(1)}
      {count != null && <span className="muted"> ({count})</span>}
    </span>
  )
}

/** Profile picture, or initials when there is none. The name is always written next to it, so alt is empty. */
export function FixerAvatar({ fixer, big = false }) {
  const [failed, setFailed] = useState(false)
  const cls = `avatar ${big ? 'big' : ''}`
  if (fixer.avatar && !failed) {
    return <img className={`${cls} photo`} src={photoUrl(fixer.avatar.token)} alt="" width={big ? 96 : 48} height={big ? 96 : 48}
      loading="lazy" decoding="async" onError={() => setFailed(true)} />
  }
  return <span className={cls} aria-hidden="true">{initials(fixer.name)}</span>
}

/** "12 years' experience · Speaks English, Twi" */
export function FixerFacts({ fixer }) {
  const years = fixer.years_experience
  if (years == null && !fixer.languages) return null
  return (
    <p className="fixer-facts small">
      {years != null && <span><Clock size={14} aria-hidden="true" /> {years === 0 ? 'Less than a year' : `${years} year${years === 1 ? '' : 's'}`} experience</span>}
      {fixer.languages && <span><Languages size={14} aria-hidden="true" /> Speaks {fixer.languages}</span>}
    </p>
  )
}

/** Pictures of past work, with a full-size viewer (keyboard: arrows to move, Escape to close). */
export function WorkGallery({ photos, name, limit }) {
  const [open, setOpen] = useState(null)
  const dialog = useRef(null)
  useEffect(() => {
    const d = dialog.current
    if (!d) return
    if (open != null && !d.open) d.showModal()
    if (open == null && d.open) d.close()
  }, [open])
  if (!photos?.length) return null
  const shown = limit ? photos.slice(0, limit) : photos
  const move = (step) => setOpen((i) => (i + step + photos.length) % photos.length)
  const cur = open != null ? photos[open] : null
  return (
    <>
      <ul className="work-gallery" aria-label={`Pictures of ${name}’s work`}>
        {shown.map((p, i) => (
          <li key={p.token}>
            <button type="button" className="work-thumb" onClick={() => setOpen(i)} aria-label={`Open picture ${i + 1} of ${photos.length}${p.caption ? `: ${p.caption}` : ''}`}>
              <img src={photoUrl(p.token)} alt="" loading="lazy" decoding="async" width="320" height="240" />
            </button>
            {p.caption && <span className="small">{p.caption}</span>}
          </li>
        ))}
        {limit && photos.length > limit && <li className="more small muted">+{photos.length - limit} more</li>}
      </ul>
      <dialog ref={dialog} className="lightbox" aria-label={`${name}’s work`} onClose={() => setOpen(null)}
        onKeyDown={(e) => { if (e.key === 'ArrowRight') move(1); if (e.key === 'ArrowLeft') move(-1) }}
        onClick={(e) => { if (e.target === dialog.current) setOpen(null) }}>
        {cur && (
          <figure>
            <img src={photoUrl(cur.token)} alt={cur.caption || `Work by ${name}`} />
            <figcaption>{cur.caption || `Work by ${name}`} <span className="muted">({open + 1} of {photos.length})</span></figcaption>
          </figure>
        )}
        <div className="lightbox-bar">
          {photos.length > 1 && <button type="button" onClick={() => move(-1)} aria-label="Previous picture"><ChevronLeft size={20} /></button>}
          {photos.length > 1 && <button type="button" onClick={() => move(1)} aria-label="Next picture"><ChevronRight size={20} /></button>}
          <button type="button" onClick={() => setOpen(null)} aria-label="Close"><X size={20} /> Close</button>
        </div>
      </dialog>
    </>
  )
}

/** Shown under a price: the fixer's picture, work and details, so customers can judge before choosing. */
export function FixerMore({ fixer }) {
  const first = fixer.name.split(' ')[0]
  const has = fixer.work_photos?.length || fixer.bio || fixer.years_experience != null || fixer.languages
  if (!has) return null
  return (
    <details className="fixer-more">
      <summary>See {first}’s work and profile{fixer.work_photos?.length ? ` (${fixer.work_photos.length} photo${fixer.work_photos.length === 1 ? '' : 's'})` : ''}</summary>
      <FixerFacts fixer={fixer} />
      {fixer.bio && <p className="small" style={{ whiteSpace: 'pre-wrap' }}>{fixer.bio}</p>}
      <WorkGallery photos={fixer.work_photos} name={first} />
      {fixer.public_profile && <p className="small"><a href={`/fixers/${fixer.id}`} target="_blank" rel="noreferrer">Open {first}’s full profile and reviews</a></p>}
    </details>
  )
}

export function FixerCard({ fixer, children }) {
  return (
    <div className="fixer-card">
      <FixerAvatar fixer={fixer} />
      <div className="who">
        <strong>{fixer.name}</strong>
        <div className="small muted">
          <Stars value={fixer.rating} count={fixer.ratings} /> · {fixer.jobs_completed} job{fixer.jobs_completed === 1 ? '' : 's'} done
          {fixer.area && <> · {fixer.area}</>}
        </div>
        <TrustBadges fixer={fixer} />
      </div>
      {children}
    </div>
  )
}

export function TrustBadges({ fixer }) {
  const badges = [
    fixer.id_verified && [IdCard, 'Ghana Card checked'],
    fixer.references_checked && [BadgeCheck, 'References checked'],
    fixer.jobs_completed >= 5 && [Star, `${fixer.jobs_completed} jobs done`],
  ].filter(Boolean)
  if (!badges.length) return null
  return (
    <ul className="trust-badges" aria-label="Checks done on this fixer">
      {badges.map(([Icon, label]) => <li key={label}><Icon size={13} aria-hidden="true" /> {label}</li>)}
    </ul>
  )
}

/** Itemised price: labour (or inspection fee), materials, guarantee, time. */
export function PriceBreakdown({ quote, inspection = false }) {
  const money = (v) => `GH₵${Number(v || 0).toLocaleString()}`
  const rows = [
    [inspection ? 'Inspection fee' : 'Labour', money(quote.labour_amount ?? quote.amount)],
    !inspection && quote.materials_amount > 0 && ['Materials (estimate)', money(quote.materials_amount)],
    !inspection && ['Guarantee on the work', quote.warranty_days ? `${quote.warranty_days} days` : 'None offered'],
    quote.duration_text && ['Time needed', quote.duration_text],
  ].filter(Boolean)
  return (
    <dl className="price-breakdown">
      {rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
    </dl>
  )
}

const ANSWER_TEXT = { yes: 'Yes', no: 'No', not_sure: 'Not sure' }

/** The customer's quick-check answers, as a list (long questions break a two-column layout on phones). */
export function IntakeAnswers({ answers }) {
  const rows = Object.entries(answers || {})
  if (!rows.length) return null
  return (
    <ul className="intake-answers" aria-label="Quick checks by the customer">
      {rows.map(([q, a]) => <li key={q}><span>{q}</span> <strong>{ANSWER_TEXT[a] || a}</strong></li>)}
    </ul>
  )
}

export const FACES = [[1, '😞', 'Very unhappy'], [2, '🙁', 'Unhappy'], [3, '😐', 'Okay'], [4, '🙂', 'Happy'], [5, '😄', 'Very happy']]

export function RatingPicker({ value, onChange, label = 'Rating from 1 to 5' }) {
  return (
    <div className="rating" role="radiogroup" aria-label={label}>
      {FACES.map(([n, face, text]) => (
        <button type="button" key={n} role="radio" aria-checked={value === n} onClick={() => onChange(n)}
          aria-label={`${n}: ${text}`}>
          <span className="face" aria-hidden="true">{face}</span>{text}
        </button>
      ))}
    </div>
  )
}

/** Protected photo: fetched with the right credentials, shown from a blob URL. */
function Photo({ path, headers, alt }) {
  const [src, setSrc] = useState(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let url
    let alive = true
    api(path, { raw: true, headers })
      .then((r) => r.blob())
      .then((b) => { url = URL.createObjectURL(b); if (alive) setSrc(url) })
      .catch(() => alive && setFailed(true))
    return () => { alive = false; if (url) URL.revokeObjectURL(url) }
  }, [path]) // eslint-disable-line react-hooks/exhaustive-deps
  if (failed) return <span className="photo-missing"><ImageOff size={20} /></span>
  return src ? <a href={src} target="_blank" rel="noreferrer"><img src={src} alt={alt} /></a> : <span className="photo-missing"><span className="spinner" /></span>
}

const KIND_LABELS = { problem: 'Problem', before: 'Before', after: 'After' }

export function PhotoGrid({ photos, pathFor, headers }) {
  if (!photos?.length) return null
  return (
    <div className="photo-grid">
      {photos.map((p) => (
        <figure key={p.id}>
          <Photo path={pathFor(p)} headers={headers} alt={`${KIND_LABELS[p.kind] || p.kind} photo`} />
          <figcaption>{KIND_LABELS[p.kind] || p.kind}</figcaption>
        </figure>
      ))}
    </div>
  )
}

const STEPS = [
  ['Posted', ['open']],
  ['Fixer chosen', ['assigned']],
  ['Working', ['in_progress']],
  ['Done', ['done', 'disputed']],
  ['Confirmed', ['completed']],
]

export function JobSteps({ status }) {
  const current = STEPS.findIndex(([, s]) => s.includes(status))
  const stopped = status === 'cancelled' || status === 'disputed'
  return (
    <ol className={`progress ${stopped ? 'stopped' : ''}`} aria-label="Progress" style={{ padding: 0 }}>
      {STEPS.map(([label], i) => {
        const done = status === 'completed' ? i <= current : i < current
        const state = done ? 'done' : i === current ? 'current' : ''
        return (
          <li key={label} className={state} aria-current={state === 'current' ? 'step' : undefined}>
            <span className="dot">{done ? <CheckCircle2 size={15} /> : i + 1}</span>{label}
          </li>
        )
      })}
    </ol>
  )
}

const EVENT_LABELS = {
  posted: 'Job posted', quote_sent: 'Price sent', quote_updated: 'Price changed', quote_withdrawn: 'Price withdrawn',
  quote_accepted: 'Price accepted', started: 'Work started', done: 'Marked as done', confirmed: 'Confirmed by customer',
  auto_confirmed: 'Confirmed automatically', disputed: 'Problem reported', dispute_settled: 'Settled by coordinator',
  cancelled: 'Cancelled', photo_added: 'Photo added', customer_rated: 'Customer rated',
  variation_requested: 'Extra cost asked for', variation_approved: 'Extra cost approved',
  variation_declined: 'Extra cost declined',
}

export function JobHistory({ events }) {
  if (!events?.length) return null
  return (
    <ol className="timeline">
      {[...events].reverse().map((e, i) => (
        <li key={i}><strong>{EVENT_LABELS[e.type] || e.type}</strong>{e.note && <> — {e.note}</>}<br /><span>{fmtDate(e.at)}</span></li>
      ))}
    </ol>
  )
}

/** Turn a phone like 233241112222 into links for calling and WhatsApp. */
export function ContactButtons({ phone, name }) {
  if (!phone) return null
  const digits = phone.replace(/\D/g, '')
  return (
    <div className="row wrap" style={{ margin: '0.5rem 0 0' }}>
      <a className="button small" href={`tel:+${digits}`}>Call {name}</a>
      <a className="button small" href={`https://wa.me/${digits}`} target="_blank" rel="noreferrer">WhatsApp</a>
      <span className="small muted" translate="no">+{digits}</span>
    </div>
  )
}

export async function loadSkills() {
  return api('/hire/skills')
}
