import { useEffect, useState } from 'react'
import { api } from '../api.js'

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
            {rows.map((r) => (
              <tr key={r.tracking_id}>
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
