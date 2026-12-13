import { Suspense, lazy, useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Copy, List, Map as MapIcon, Search, Users } from 'lucide-react'
import { CategoryIcon, Empty, Loading, PageHead, StatusPill } from '../components/ui.jsx'
import { api } from '../api.js'
import { useAuth } from '../auth.jsx'
import { SLA_LABELS, dueText, fmtDate } from '../labels.js'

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
  const nav = useNavigate()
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

  const presetActive = (preset) => {
    const keys = ['status', 'active_only', 'sla']
    return keys.every((k) => (params.get(k) || '') === (preset[k] || ''))
  }
  const applyPreset = (preset) => setParams(new URLSearchParams({
    ...(params.get('mine') ? { mine: '1' } : {}), ...(params.get('view') ? { view: params.get('view') } : {}),
    ...(params.get('category_id') ? { category_id: params.get('category_id') } : {}), ...preset,
  }))

  return (
    <section>
      <PageHead title={user.role === 'responder' ? 'My team’s jobs' : 'Tickets'}
        subtitle={loading ? 'Loading…' : `${rows.length} ticket${rows.length === 1 ? '' : 's'} in this view`}>
        <div className="segmented" role="group" aria-label="View">
          <button className={view === 'list' ? 'on' : ''} aria-pressed={view === 'list'} onClick={() => setFilter('view', '')}><List size={16} /> List</button>
          <button className={view === 'map' ? 'on' : ''} aria-pressed={view === 'map'} onClick={() => setFilter('view', 'map')}><MapIcon size={16} /> Map</button>
        </div>
      </PageHead>
      <div className="chips" role="group" aria-label="Quick filters" style={{ marginBottom: '0.75rem' }}>
        {PRESETS.map(([label, preset]) => (
          <button key={label} className={`chip ${presetActive(preset) ? 'on' : ''}`} aria-pressed={presetActive(preset)}
            onClick={() => applyPreset(preset)}>{label}</button>
        ))}
      </div>
      <div className="toolbar">
        <div className="search grow">
          <Search size={17} />
          <input placeholder="Search ID, description or landmark" defaultValue={params.get('q') || ''}
            onKeyDown={(e) => e.key === 'Enter' && setFilter('q', e.target.value)} aria-label="Search (press Enter)" />
        </div>
        <select value={params.get('category_id') || ''} onChange={(e) => setFilter('category_id', e.target.value)}
          aria-label="Category" style={{ width: 'auto', minWidth: 200 }}>
          <option value="">All categories</option>
          {cats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {loading ? <Loading /> : view === 'map' ? (
        <Suspense fallback={<Loading text="Loading map…" />}><TicketMap tickets={rows} /></Suspense>
      ) : (
        <div className="table-wrap responsive">
          <table>
            <thead>
              <tr><th>Ticket</th><th>Problem</th><th>Status</th><th>Priority</th>
                <th>Assigned to</th><th>Deadline</th><th className="col-wide">Reported</th></tr>
            </thead>
            <tbody>
              {rows.map((t) => (
                <tr key={t.id} className={`clickable ${t.sla_state === 'overdue' ? 'overdue' : ''}`}
                  onClick={(e) => { if (!e.target.closest('a')) nav(`/staff/tickets/${t.id}`) }}>
                  <td data-label="" className="nowrap">
                    <Link className="id-link" to={`/staff/tickets/${t.id}`}>{t.public_tracking_id}</Link>
                    {t.possible_duplicate && <span className="badge warn" title="Possible duplicate"><Copy size={11} /> dup?</span>}
                    {t.stage_alerts?.length > 0 && <span className="badge warn" title="The partner missed a stage clock">stage missed</span>}
                    {t.is_test && <span className="badge" title="Test ticket for a partner that is not ready yet">test</span>}
                  </td>
                  <td data-label="">
                    <div className="cat-cell"><CategoryIcon code={t.category.code} chip small />
                      <span style={{ minWidth: 0 }}>{t.category.name}
                        <div className="small muted" style={{ fontWeight: 400, maxWidth: 260, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{t.description}</div>
                      </span>
                    </div>
                  </td>
                  <td data-label="Status"><StatusPill status={t.status} /></td>
                  <td data-label="Priority" title={`${t.confirmations} report(s), ${t.affected} more say it affects them`}>
                    <strong>{t.priority_score}</strong>{t.confirmations + t.affected > 1 && <span className="badge gold"><Users size={11} /> {t.confirmations + t.affected}</span>}
                  </td>
                  <td data-label="Assigned to" className="org-cell">{t.assigned_organization_name || <span className="muted">Unassigned</span>}
                    {t.resolution_track && <span className="badge">Track {t.resolution_track}</span>}</td>
                  <td data-label="Deadline" className={`sla sla-${t.sla_state}`}>{SLA_LABELS[t.sla_state]}
                    {['on_track', 'due_soon', 'overdue'].includes(t.sla_state) && <div className="small" style={{ fontWeight: 500 }}>{dueText(t.sla_due_at)}</div>}
                  </td>
                  <td data-label="Reported" className="col-wide nowrap small muted">{fmtDate(t.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!rows.length && <Empty title="No tickets here">Nothing matches these filters. Try another quick filter.</Empty>}
        </div>
      )}
    </section>
  )
}
