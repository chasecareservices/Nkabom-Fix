import { useEffect, useState } from 'react'
import { api, downloadFile } from '../api.js'
import { STATUS_LABELS } from '../labels.js'
import { Download, Filter, Inbox, ShieldCheck, Smile, Timer } from 'lucide-react'
import { Loading, PageHead } from '../components/ui.jsx'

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

  if (error) return <p className="error" role="alert">{error}</p>
  if (!m) return <Loading />

  const groups = [
    ['Volume', Inbox, [
      ['Reports received', m.reports_received],
      ['Unique problems', m.unique_tickets],
      ['Duplicate rate', pct(m.duplicate_rate)],
      ['Routed to a fixer', pct(m.routing_success_rate)],
    ]],
    ['Speed', Timer, [
      ['Median first response', hrs(m.median_first_response_hours)],
      ['Median time to close', hrs(m.median_closure_hours)],
      ['Deadlines met', pct(m.sla_compliance_rate), m.sla_compliance_rate >= 0.8 ? 'good' : ''],
      ['Overdue right now', m.overdue_open_tickets, m.overdue_open_tickets > 0 ? 'alert' : 'good'],
    ]],
    ['Quality', ShieldCheck, [
      ['Verified fixed', m.closed_tickets, 'good'],
      ['Reopened', m.reopened_tickets, m.reopened_tickets > 0 ? 'alert' : ''],
      ['Track A closed', `${m.track_outcomes.A.closed}/${m.track_outcomes.A.tickets}`],
      ['Track B closed', `${m.track_outcomes.B.closed}/${m.track_outcomes.B.tickets}`],
    ]],
    ['Residents', Smile, [
      ['Average rating', m.satisfaction.average_rating != null ? `${m.satisfaction.average_rating}/5` : '—'],
      ['Satisfied (4–5)', pct(m.satisfaction.satisfied_rate)],
      ['Feedback response rate', pct(m.satisfaction.response_rate)],
      ['Cost per closed problem', m.cost_per_closed_ticket ?? '—'],
    ]],
  ]

  return (
    <section>
      <PageHead title="Pilot dashboard" subtitle="How well the loop is closing: volume, speed, quality and what residents think.">
        <button onClick={() => downloadFile('/metrics/export.csv', 'tickets.csv')}><Download size={17} /> Export CSV</button>
      </PageHead>
      <div className="card toolbar" style={{ padding: '0.75rem' }}>
        <Filter size={17} color="var(--muted)" aria-hidden="true" />
        <select value={filters.category_id} onChange={(e) => setFilters({ ...filters, category_id: e.target.value })}
          aria-label="Category" style={{ width: 'auto', minWidth: 200 }}>
          <option value="">All categories</option>
          {cats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <label className="inline" style={{ margin: 0, alignItems: 'center' }}>From
          <input type="date" value={filters.date_from} onChange={(e) => setFilters({ ...filters, date_from: e.target.value })} style={{ margin: 0 }} /></label>
        <label className="inline" style={{ margin: 0, alignItems: 'center' }}>To
          <input type="date" value={filters.date_to} onChange={(e) => setFilters({ ...filters, date_to: e.target.value })} style={{ margin: 0 }} /></label>
      </div>
      {groups.map(([title, Icon, items]) => (
        <div className="kpi-group" key={title}>
          <h2><Icon size={15} /> {title}</h2>
          <div className="kpis">
            {items.map(([label, value, tone]) => (
              <div className={`kpi ${tone || ''}`} key={label}><div className="kpi-value">{value}</div><div className="kpi-label">{label}</div></div>
            ))}
          </div>
        </div>
      ))}
      <div className="grid2">
        <Breakdown title="Tickets by status" data={m.tickets_by_status} labels={STATUS_LABELS} />
        <Breakdown title="Which fixers have the work" data={m.tickets_by_responder} />
        <Breakdown title="Tickets by category" data={m.tickets_by_category} />
        <Breakdown title="How people report" data={m.reports_by_channel} />
        <Breakdown title={`Resident ratings (${m.satisfaction.responses} responses)`} data={m.satisfaction.ratings}
          labels={{ 1: '1 – very unhappy', 2: '2', 3: '3', 4: '4', 5: '5 – very happy' }} keepOrder />
        <div className="card">
          <h3>How these are measured</h3>
          <ul className="small" style={{ paddingLeft: '1.1rem', margin: 0 }}>
            {Object.entries(m.definitions).map(([k, v]) => <li key={k} style={{ marginBottom: '0.35rem' }}><strong style={{ textTransform: 'capitalize' }}>{k.replaceAll('_', ' ')}:</strong> {v}</li>)}
          </ul>
        </div>
      </div>
    </section>
  )
}
