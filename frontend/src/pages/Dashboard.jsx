import { useEffect, useState } from 'react'
import { api, downloadFile } from '../api.js'
import { STATUS_LABELS } from '../labels.js'

const pct = (v) => (v == null ? '—' : `${Math.round(v * 100)}%`)
const hrs = (v) => (v == null ? '—' : v < 48 ? `${v} h` : `${(v / 24).toFixed(1)} days`)

function Breakdown({ title, data, labels, keepOrder }) {
  const entries = Object.entries(data || {})
  if (!keepOrder) entries.sort((a, b) => b[1] - a[1])
  const max = Math.max(1, ...entries.map(([, v]) => v))
  return (
    <div className="card">
      <h3>{title}</h3>
      {!entries.length && <p className="muted small">No data yet.</p>}
      <ul className="bars">
        {entries.map(([k, v]) => (
          <li key={k}>
            <span className="bar-label">{labels?.[k] || k}</span>
            <span className="bar"><span style={{ width: `${(v / max) * 100}%` }} /></span>
            <span className="bar-value">{v}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function Dashboard() {
  const [m, setM] = useState(null)
  const [cats, setCats] = useState([])
  const [filters, setFilters] = useState({ category_id: '', date_from: '', date_to: '' })
  const [error, setError] = useState('')

  useEffect(() => { api('/config/categories').then(setCats) }, [])
  useEffect(() => {
    const qs = new URLSearchParams(Object.entries(filters).filter(([, v]) => v))
    if (filters.date_to) qs.set('date_to', `${filters.date_to}T23:59:59`)
    api(`/metrics/summary?${qs}`).then(setM).catch((e) => setError(e.message))
  }, [filters])

  if (error) return <p className="error">{error}</p>
  if (!m) return <p className="muted">Loading…</p>

  const kpis = [
    ['Reports received', m.reports_received],
    ['Unique tickets', m.unique_tickets],
    ['Duplicate rate', pct(m.duplicate_rate)],
    ['Routed to a resolver', pct(m.routing_success_rate)],
    ['Median first response', hrs(m.median_first_response_hours)],
    ['Median closure time', hrs(m.median_closure_hours)],
    ['SLA compliance', pct(m.sla_compliance_rate)],
    ['Overdue open tickets', m.overdue_open_tickets],
    ['Verified closed', m.closed_tickets],
    ['Reopened', m.reopened_tickets],
    ['Resident rating', m.satisfaction.average_rating != null ? `${m.satisfaction.average_rating} / 5` : '—'],
    ['Satisfied (4–5)', pct(m.satisfaction.satisfied_rate)],
    ['Feedback response rate', pct(m.satisfaction.response_rate)],
    ['Cost per report', m.cost_per_report ?? '—'],
    ['Cost per closed ticket', m.cost_per_closed_ticket ?? '—'],
  ]

  return (
    <section>
      <div className="row space">
        <h1>Pilot dashboard</h1>
        <button className="secondary" onClick={() => downloadFile('/metrics/export.csv', 'tickets.csv')}>Export CSV</button>
      </div>
      <div className="row wrap">
        <select value={filters.category_id} onChange={(e) => setFilters({ ...filters, category_id: e.target.value })} aria-label="Category">
          <option value="">All categories</option>
          {cats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <label className="inline">From <input type="date" value={filters.date_from} onChange={(e) => setFilters({ ...filters, date_from: e.target.value })} /></label>
        <label className="inline">To <input type="date" value={filters.date_to} onChange={(e) => setFilters({ ...filters, date_to: e.target.value })} /></label>
      </div>
      <div className="kpis">
        {kpis.map(([label, value]) => (
          <div className="card kpi" key={label}><div className="kpi-value">{value}</div><div className="kpi-label">{label}</div></div>
        ))}
      </div>
      <div className="grid2">
        <Breakdown title="Tickets by status" data={m.tickets_by_status} labels={STATUS_LABELS} />
        <Breakdown title="Reports by channel" data={m.reports_by_channel} />
        <Breakdown title="Tickets by category" data={m.tickets_by_category} />
        <Breakdown title="Tickets by responder" data={m.tickets_by_responder} />
        <Breakdown title={`Resident ratings (${m.satisfaction.responses} responses)`} data={m.satisfaction.ratings}
          labels={{ 1: '1 – very unhappy', 2: '2', 3: '3', 4: '4', 5: '5 – very happy' }} keepOrder />
        <div className="card">
          <h3>Resolution tracks</h3>
          <p>Track A (institutional): {m.track_outcomes.A.closed} closed of {m.track_outcomes.A.tickets}</p>
          <p>Track B (community micro-fix): {m.track_outcomes.B.closed} closed of {m.track_outcomes.B.tickets}</p>
        </div>
        <div className="card">
          <h3>Definitions</h3>
          <ul className="small">{Object.entries(m.definitions).map(([k, v]) => <li key={k}><strong>{k.replaceAll('_', ' ')}:</strong> {v}</li>)}</ul>
        </div>
      </div>
    </section>
  )
}
