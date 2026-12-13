import { useEffect, useState } from 'react'
import {
  BadgeCheck, BrickWall, Bug, CheckCircle2, Droplets, Flame, Hammer, House, IdCard, ImageOff, PaintRoller, Plug,
  ShieldCheck, Snowflake, Sparkles, Star, SunMedium, Toilet, Wrench, Zap,
} from 'lucide-react'
import { api } from '../../api.js'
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

export function FixerCard({ fixer, children }) {
  return (
    <div className="fixer-card">
      <span className="avatar" aria-hidden="true">{initials(fixer.name)}</span>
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
