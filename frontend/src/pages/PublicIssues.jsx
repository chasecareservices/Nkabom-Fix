import { useEffect, useState } from 'react'
import {
  CalendarRange, Check, CheckCircle2, ChevronLeft, ChevronRight, Clock3, Globe2, HandHeart, Inbox, ShieldCheck, Smile, Users,
} from 'lucide-react'
import { api } from '../api.js'
import { backedRefs, deviceId, setBacked } from '../offline.js'
import { CategoryIcon, Empty, Loading, PageHead, StatusPill } from '../components/ui.jsx'

function WeeklySummary() {
  const [weeksAgo, setWeeksAgo] = useState(0)
  const [s, setS] = useState(null)
  useEffect(() => { api(`/public/summary?weeks_ago=${weeksAgo}`).then(setS).catch(() => setS(null)) }, [weeksAgo])
  if (!s) return null
  const stats = [
    [Inbox, 'Reports received', s.reports_received],
    [CalendarRange, 'New issues', s.new_issues],
    [CheckCircle2, 'Fixed and verified', s.issues_fixed, 'good'],
    [Clock3, 'Still open', s.open_issues],
    [Clock3, 'Median days to fix', s.median_days_to_fix ?? '—'],
    [Smile, 'Resident rating', s.average_rating != null ? `${s.average_rating}/5` : '—'],
  ]
  return (
    <div className="card">
      <div className="card-head">
        <h2><CalendarRange size={20} color="var(--green-600)" /> {s.period_start} – {s.period_end}</h2>
        <div className="segmented" aria-label="Choose week">
          <button onClick={() => setWeeksAgo(weeksAgo + 1)} disabled={weeksAgo >= 52} aria-label="Earlier week"><ChevronLeft size={16} /> Earlier</button>
          <button onClick={() => setWeeksAgo(weeksAgo - 1)} disabled={weeksAgo === 0} aria-label="Later week">Later <ChevronRight size={16} /></button>
        </div>
      </div>
      <div className="kpis">
        {stats.map(([Icon, label, value, tone]) => (
          <div className={`kpi ${tone || ''}`} key={label}>
            <Icon size={18} className="kpi-icon" aria-hidden="true" />
            <div className="kpi-value">{value}</div><div className="kpi-label">{label}</div>
          </div>
        ))}
      </div>
      {s.ratings_count > 0 && <p className="small muted">Rating based on {s.ratings_count} resident response(s).</p>}
      {s.by_category.length > 0 && (
        <>
          <h3 style={{ marginTop: '1rem' }}>By type of problem</h3>
          <ul className="bars">
            {s.by_category.map((c) => {
              const max = Math.max(1, ...s.by_category.map((x) => x.reported))
              return (
                <li key={c.category}>
                  <span className="bar-label">{c.category}</span>
                  <span className="bar" title={`${c.fixed} of ${c.reported} fixed`}><span style={{ width: `${(c.reported / max) * 100}%` }} /></span>
                  <span className="bar-value">{c.reported}</span>
                </li>
              )
            })}
          </ul>
        </>
      )}
    </div>
  )
}

const FILTERS = [['', 'All'], ['open', 'Open'], ['closed', 'Fixed']]

const people = (n) => `${n} ${n === 1 ? 'person' : 'people'}`

/** "This affects me too": one tap per phone per problem. Tap again to take it back. */
function AffectedCell({ row, backed, onChange }) {
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const total = row.confirmations + row.affected
  const toggle = async () => {
    setBusy(true)
    setMsg('')
    try {
      const res = await api(`/public/issues/${encodeURIComponent(row.ref)}/affected`, {
        method: 'POST', body: { device_id: deviceId(), affected: !backed },
      })
      onChange(row.ref, !backed, res.affected)
    } catch (e) {
      setMsg(e.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="affected-cell">
      <span className="affected-count" title={`${people(row.confirmations)} reported it · ${people(row.affected)} said it affects them too`}>
        <Users size={14} style={{ verticalAlign: '-2px', color: 'var(--muted)' }} /> {total}
      </span>
      {row.is_open && (
        <button type="button" className={`small affect ${backed ? 'on' : ''}`} onClick={toggle} disabled={busy}
          aria-pressed={backed}
          aria-label={backed ? `You said this ${row.category.toLowerCase()} affects you. Tap to undo.` : `This ${row.category.toLowerCase()} affects me too`}>
          {backed ? <><Check size={15} /> Affects me</> : <><HandHeart size={15} /> Affects me too</>}
        </button>
      )}
      {msg && <span className="small error" role="alert">{msg}</span>}
    </div>
  )
}

export default function PublicIssues() {
  const [rows, setRows] = useState(null)
  const [filter, setFilter] = useState('')
  const [error, setError] = useState('')
  const [backed, setBackedState] = useState(backedRefs)

  const onAffected = (ref, on, count) => {
    setBacked(ref, on)
    setBackedState(backedRefs())
    setRows((rs) => rs.map((r) => (r.ref === ref ? { ...r, affected: count } : r)))
  }

  useEffect(() => {
    api(`/public/issues${filter ? `?status=${filter}` : ''}`).then(setRows).catch((e) => setError(e.message))
  }, [filter])

  return (
    <section>
      <PageHead eyebrow={<><Globe2 size={14} /> Open data</>} title="Neighbourhood status"
        subtitle="What has been reported, and what has been fixed. Updated live." />
      <p className="notice gold"><ShieldCheck size={18} style={{ flexShrink: 0, marginTop: 2 }} />
        Anonymous: no names, phone numbers or exact household locations. Locations are rounded to about 100 m.</p>
      <p className="notice small" style={{ marginTop: '0.75rem' }}><HandHeart size={18} style={{ flexShrink: 0, marginTop: 2 }} />
        <span>Is one of these problems affecting you too? Tap <strong>Affects me too</strong> instead of reporting it again.
          It moves the problem up the list. No name or number needed.</span></p>
      <div style={{ height: '1rem' }} />
      <WeeklySummary />

      <div className="card-head" style={{ marginTop: '2rem' }}>
        <h2>All issues</h2>
        <div className="segmented" role="tablist" aria-label="Filter issues">
          {FILTERS.map(([v, l]) => (
            <button key={v} role="tab" aria-selected={filter === v} className={filter === v ? 'on' : ''} onClick={() => setFilter(v)}>{l}</button>
          ))}
        </div>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {rows === null ? <Loading /> : (
        <div className="table-wrap responsive">
          <table>
            <thead><tr><th>Issue</th><th>Approx. location</th><th>Status</th><th>Reported</th><th>People affected</th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.ref}>
                  <td data-label=""><span className="cat-cell"><CategoryIcon code={r.category_code} chip small />{r.category}</span></td>
                  <td data-label="Location">{r.approximate_location || r.zone}</td>
                  <td data-label="Status"><StatusPill status={r.status_code} label={r.status} /></td>
                  <td data-label="Reported" className="nowrap">{r.reported_on}</td>
                  <td data-label="Affected"><AffectedCell row={r} backed={backed.has(r.ref)} onChange={onAffected} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          {!rows.length && <Empty title="No issues to show">Nothing matches this filter yet.</Empty>}
        </div>
      )}
    </section>
  )
}
