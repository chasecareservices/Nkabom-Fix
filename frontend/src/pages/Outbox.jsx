import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { fmtDate } from '../labels.js'

/** Mock notification provider outbox: every message the system would have sent. */
export default function Outbox() {
  const [rows, setRows] = useState([])
  const [error, setError] = useState('')
  const [ran, setRan] = useState(null)

  const load = () => api('/notifications?limit=200').then(setRows).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])

  const runEscalations = async () => {
    setRan(await api('/admin/run-escalations', { method: 'POST' }))
    load()
  }

  return (
    <section>
      <h1>Outgoing messages (mock provider)</h1>
      <div className="row">
        <button className="secondary" onClick={load}>Refresh</button>
        <button className="secondary" onClick={runEscalations}>Run SLA check now</button>
        {ran && <span className="muted small">Reminders {ran.reminders}, coordinator escalations {ran.coordinator_escalations}, oversight {ran.oversight_escalations}</span>}
      </div>
      {error && <p className="error">{error}</p>}
      <div className="table-wrap">
        <table>
          <thead><tr><th>When</th><th>To</th><th>Channel</th><th>Template</th><th>Message</th></tr></thead>
          <tbody>
            {rows.map((n) => (
              <tr key={n.id}>
                <td className="nowrap">{fmtDate(n.created_at)}</td>
                <td>{n.audience}: {n.recipient_ref}</td><td>{n.channel}</td><td>{n.template}</td><td>{n.body}{n.error && <div className="error small">Not delivered: {n.error}</div>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
