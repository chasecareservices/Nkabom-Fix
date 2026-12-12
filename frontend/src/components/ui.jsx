import {
  AlertTriangle, Building2, CircleDot, Droplets, Inbox, Lightbulb, Trash2, Waves,
} from 'lucide-react'
import { STATUS_LABELS } from '../labels.js'

const CATEGORY_ICONS = {
  water_leak: Droplets,
  solid_waste: Trash2,
  drainage: Waves,
  streetlight: Lightbulb,
  facility: Building2,
}
const CATEGORY_TONES = { water_leak: 'blue', solid_waste: 'clay', drainage: '', streetlight: 'gold', facility: '' }

/** Icon for a problem category; unknown categories get a neutral marker. */
export function CategoryIcon({ code, size = 20, chip = false, small = false }) {
  const Icon = CATEGORY_ICONS[code] || (code ? CircleDot : AlertTriangle)
  if (!chip) return <Icon size={size} aria-hidden="true" />
  return (
    <span className={`icon-chip ${small ? 'sm' : ''} ${CATEGORY_TONES[code] || ''}`}>
      <Icon size={small ? 17 : size} aria-hidden="true" />
    </span>
  )
}

export function StatusPill({ status, label, big = false }) {
  return <span className={`status status-${status} ${big ? 'big' : ''}`}>{label || STATUS_LABELS[status] || status}</span>
}

export function Loading({ text = 'Loading…' }) {
  return <div className="loading" role="status"><span className="spinner" aria-hidden="true" />{text}</div>
}

export function Empty({ icon: Icon = Inbox, title, children }) {
  return (
    <div className="empty">
      <Icon size={40} aria-hidden="true" />
      {title && <p><strong>{title}</strong></p>}
      {children && <div className="small">{children}</div>}
    </div>
  )
}

export function PageHead({ eyebrow, title, subtitle, children }) {
  return (
    <div className="page-head">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {children && <div className="row wrap" style={{ margin: 0 }}>{children}</div>}
    </div>
  )
}

export const initials = (name = '') => name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join('').toUpperCase()
