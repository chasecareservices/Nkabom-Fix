import { useEffect, useState } from 'react'
import { AlarmClock, RefreshCw } from 'lucide-react'
import { api } from '../api.js'
import { Empty, PageHead } from '../components/ui.jsx'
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
      <PageHead title="Messages" subtitle="Everything the system has sent to residents and staff: WhatsApp, or website-only when no number is set.">
        <button onClick={load}><RefreshCw size={16} /> Refresh</button>
        <button onClick={runEscalations}><AlarmClock size={16} /> Run deadline check now</button>
      </PageHead>
      {ran && <p className="notice" role="status">Reminders {ran.reminders} · coordinator escalations {ran.coordinator_escalations} · oversight {ran.oversight_escalations}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="table-wrap responsive">
        <table>
          <thead><tr><th>When</th><th>To</th><th>Channel</th><th>Message</th><th>Status</th></tr></thead>
          <tbody>
            {rows.map((n) => (
              <tr key={n.id}>
                <td data-label="When" className="nowrap small muted">{fmtDate(n.created_at)}</td>
                <td data-label="To"><strong style={{ textTransform: 'capitalize' }}>{n.audience}</strong><div className="small muted mono">{n.recipient_ref}</div></td>
                <td data-label="Channel"><span className="badge" style={{ margin: 0 }}>{n.channel}</span></td>
                <td data-label="" style={{ maxWidth: 460 }}>
                  <div className="small muted" style={{ marginBottom: 2 }}>{n.template.replaceAll('_', ' ')}</div>{n.body}
                  {n.error && <div className="error small">Not delivered: {n.error}</div>}
                </td>
                <td data-label="Status"><span className={`status ${n.status === 'sent' ? 'status-resolved_pending_verification' : 'status-rejected'}`}>{n.status}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
        {!rows.length && <Empty title="No messages yet" />}
      </div>
    </section>
  )
}
