import { Suspense, lazy, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api.js'
import { useAuth } from '../auth.jsx'
import { SLA_LABELS, STATUS_LABELS, dueText, fmtDate } from '../labels.js'

// Loaded only when the map is opened, so the list view stays light on mobile data.
const TicketMap = lazy(() => import('./TicketMap.jsx'))

const PRESETS = [
  ['Needs triage', { status: 'new,needs_review,reopened' }],
  ['Active', { active_only: 'true' }],
  ['Overdue', { active_only: 'true', sla: 'overdue' }],
  ['Awaiting verification', { status: 'resolved_pending_verification' }],
  ['Closed', { status: 'closed' }],
  ['All', {}],
]

export default function Queue() {
  const { user } = useAuth()
  const [params, setParams] = useSearchParams()
  const [rows, setRows] = useState([])
  const [cats, setCats] = useState([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const view = params.get('view') === 'map' ? 'map' : 'list'

  useEffect(() => { api('/config/categories').then(setCats) }, [])

  useEffect(() => {
    setLoading(true)
    const qs = new URLSearchParams(params)
    if (qs.get('mine') === '1') qs.set('mine', 'true')
    qs.delete('view')
    api(`/tickets?${qs}`).then(setRows).catch((e) => setError(e.message)).finally(() => setLoading(false))
  }, [params])

  const setFilter = (k, v) => {
    const p = new URLSearchParams(params)
    if (v) p.set(k, v)
    else p.delete(k)
    setParams(p)
  }

  return (
    <section>
      <h1>{user.role === 'responder' ? 'My team’s tickets' : 'Ticket queue'}</h1>
      <div className="row wrap">
        {PRESETS.map(([label, preset]) => (
          <button key={label} className="secondary small"
            onClick={() => setParams(new URLSearchParams({ ...(params.get('mine') ? { mine: '1' } : {}), ...(params.get('view') ? { view: params.get('view') } : {}), ...preset }))}>
            {label}
          </button>
        ))}
      </div>
      <div className="row wrap">
        <select value={params.get('category_id') || ''} onChange={(e) => setFilter('category_id', e.target.value)} aria-label="Category">
          <option value="">All categories</option>
          {cats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <input placeholder="Search ID, description, landmark" defaultValue={params.get('q') || ''}
          onKeyDown={(e) => e.key === 'Enter' && setFilter('q', e.target.value)} aria-label="Search" />
      </div>
      <div className="row">
        <div className="toggle" role="group" aria-label="View">
          <button className={view === 'list' ? 'primary small' : 'secondary small'} onClick={() => setFilter('view', '')}>List</button>
          <button className={view === 'map' ? 'primary small' : 'secondary small'} onClick={() => setFilter('view', 'map')}>Map</button>
        </div>
        <span className="muted small">{rows.length} ticket(s)</span>
      </div>
      {error && <p className="error">{error}</p>}
      {loading ? <p className="muted">Loading…</p> : view === 'map' ? (
        <Suspense fallback={<p className="muted">Loading map…</p>}><TicketMap tickets={rows} /></Suspense>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>ID</th><th>Category</th><th>Description</th><th>Status</th><th>Priority</th>
                <th>Assigned</th><th>SLA</th><th>Reported</th></tr>
            </thead>
            <tbody>
              {rows.map((t) => (
                <tr key={t.id} className={t.sla_state === 'overdue' ? 'overdue' : ''}>
                  <td className="nowrap"><Link to={`/staff/tickets/${t.id}`}>{t.public_tracking_id}</Link>
                    {t.possible_duplicate && <span className="badge warn" title="Possible duplicate">dup?</span>}
                  </td>
                  <td>{t.category.name}</td>
                  <td className="clip">{t.description}</td>
                  <td><span className={`status status-${t.status}`}>{STATUS_LABELS[t.status]}</span></td>
                  <td title={`${t.confirmations} confirmation(s)`}>{t.priority_score}</td>
                  <td>{t.assigned_organization_name || '—'}{t.resolution_track && ` (${t.resolution_track})`}</td>
                  <td className={`sla sla-${t.sla_state}`}>{SLA_LABELS[t.sla_state]}
                    {['on_track', 'due_soon', 'overdue'].includes(t.sla_state) && <div className="small">{dueText(t.sla_due_at)}</div>}
                  </td>
                  <td className="nowrap small">{fmtDate(t.created_at)}</td>
                </tr>
              ))}
              {!rows.length && <tr><td colSpan={8} className="muted">No tickets match.</td></tr>}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
