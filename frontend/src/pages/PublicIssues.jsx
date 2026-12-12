import { useEffect, useState } from 'react'
import { api } from '../api.js'

function WeeklySummary() {
  const [weeksAgo, setWeeksAgo] = useState(0)
  const [s, setS] = useState(null)
  useEffect(() => { api(`/public/summary?weeks_ago=${weeksAgo}`).then(setS).catch(() => setS(null)) }, [weeksAgo])
  if (!s) return null
  const stats = [
    ['Reports received', s.reports_received],
    ['New issues', s.new_issues],
    ['Fixed and verified', s.issues_fixed],
    ['Still open', s.open_issues],
    ['Median days to fix', s.median_days_to_fix ?? '—'],
    ['Resident rating', s.average_rating != null ? `${s.average_rating} / 5 (${s.ratings_count})` : '—'],
  ]
  return (
    <div className="card">
      <div className="row space">
        <h2>Week of {s.period_start} – {s.period_end}</h2>
        <div className="row">
          <button className="secondary small" onClick={() => setWeeksAgo(weeksAgo + 1)} disabled={weeksAgo >= 52}>← Earlier</button>
          <button className="secondary small" onClick={() => setWeeksAgo(weeksAgo - 1)} disabled={weeksAgo === 0}>Later →</button>
        </div>
      </div>
      <div className="kpis">
        {stats.map(([label, value]) => (
          <div className="kpi" key={label}><div className="kpi-value">{value}</div><div className="kpi-label">{label}</div></div>
        ))}
      </div>
      {s.by_category.length > 0 && (
        <table>
          <thead><tr><th>Issue type</th><th>Reported</th><th>Fixed</th></tr></thead>
          <tbody>{s.by_category.map((c) => <tr key={c.category}><td>{c.category}</td><td>{c.reported}</td><td>{c.fixed}</td></tr>)}</tbody>
        </table>
      )}
    </div>
  )
}

export default function PublicIssues() {
  const [rows, setRows] = useState([])
  const [filter, setFilter] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    api(`/public/issues${filter ? `?status=${filter}` : ''}`).then(setRows).catch((e) => setError(e.message))
  }, [filter])

  return (
    <section>
      <h1>Neighborhood status</h1>
      <p className="muted">Anonymized: no names, phone numbers, or exact household locations. Locations are rounded to about 100 m.</p>
      <WeeklySummary />
      <h2>All issues</h2>
      <div className="row">
        {[['', 'All'], ['open', 'Open'], ['closed', 'Fixed']].map(([v, l]) => (
          <button key={v} className={filter === v ? 'primary' : 'secondary'} onClick={() => setFilter(v)}>{l}</button>
        ))}
      </div>
      {error && <p className="error">{error}</p>}
      <div className="table-wrap">
        <table>
          <thead><tr><th>Issue</th><th>Approx. location</th><th>Status</th><th>Reported</th><th>Reports</th></tr></thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                <td>{r.category}</td><td>{r.approximate_location || r.zone}</td><td>{r.status}</td>
                <td>{r.reported_on}</td><td>{r.confirmations}</td>
              </tr>
            ))}
            {!rows.length && <tr><td colSpan={5} className="muted">No issues to show.</td></tr>}
          </tbody>
        </table>
      </div>
    </section>
  )
}
