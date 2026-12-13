import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Ban, Check, HandCoins, Pause, Play, Scale } from 'lucide-react'
import { api, photoUrl } from '../../api.js'
import { cedis, fmtDate } from '../../labels.js'
import { Empty, Loading, PageHead } from '../../components/ui.jsx'
import { FixerAvatar, JobHistory, JobStatusPill, PhotoGrid, SkillIcon, Stars } from './common.jsx'

function Fixers({ status }) {
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')
  const load = useCallback(() => api(`/hire/admin/fixers${status ? `?status=${status}` : ''}`).then(setRows).catch((e) => setError(e.message)), [status])
  useEffect(() => { load() }, [load])
  const review = async (f, decision) => {
    const note = decision === 'approved' ? null : window.prompt(`Reason for ${decision === 'paused' ? 'pausing' : 'rejecting'} ${f.name} (sent to them):`)
    if (decision !== 'approved' && note === null) return
    try { await api(`/hire/admin/fixers/${f.id}/review`, { method: 'POST', body: { decision, note } }); load() } catch (e) { setError(e.message) }
  }
  const badges = async (f, change) => {
    try {
      await api(`/hire/admin/fixers/${f.id}/badges`, {
        method: 'POST', body: { id_verified: f.id_verified, references_checked: f.references_checked, ...change },
      })
      load()
    } catch (e) { setError(e.message) }
  }
  const takeDown = async (f, p) => {
    if (!window.confirm(`Take this photo down from ${f.name}'s profile?`)) return
    try { await api(`/hire/admin/fixers/${f.id}/photos/${p.id}`, { method: 'DELETE' }); load() } catch (e) { setError(e.message) }
  }
  if (!rows) return <Loading />
  if (!rows.length) return <div className="card"><Empty title={status === 'pending' ? 'No sign-ups waiting' : 'No fixers yet'}>Fixers sign up at /fixers/join.</Empty></div>
  return (
    <div className="table-wrap responsive">
      {error && <p className="error" role="alert">{error}</p>}
      <table>
        <thead><tr><th>Fixer</th><th>Skills</th><th>Checks</th><th>Record</th><th>Status</th><th /></tr></thead>
        <tbody>
          {rows.map((f) => (
            <tr key={f.id}>
              <td data-label="">
                <div className="row" style={{ margin: 0, gap: '0.5rem', alignItems: 'flex-start' }}>
                  <FixerAvatar fixer={f} />
                  <div><strong>{f.name}</strong><div className="small muted" translate="no">{f.phone}</div>{f.area_text && <div className="small muted">{f.area_text}</div>}</div>
                </div>
                {(f.avatar || f.work_photos.length > 0) && (
                  <ul className="admin-photos" aria-label={`Photos from ${f.name}`}>
                    {[f.avatar && { ...f.avatar, label: 'Profile picture' }, ...f.work_photos].filter(Boolean).map((p) => (
                      <li key={p.id}>
                        <a href={photoUrl(p.token)} target="_blank" rel="noreferrer"><img src={photoUrl(p.token)} alt={p.label || p.caption || 'Work photo'} width="56" height="56" loading="lazy" /></a>
                        <button type="button" className="small link-button" onClick={() => takeDown(f, p)}>Take down</button>
                      </li>
                    ))}
                  </ul>
                )}
              </td>
              <td data-label="Skills"><div className="row wrap" style={{ margin: 0, gap: '0.25rem' }}>{f.skills.map((s) => <SkillIcon key={s} code={s} small />)}</div></td>
              <td data-label="Checks" className="small">{f.id_type ? `${f.id_type.replace('_', ' ')} …${f.id_last4 || ''}` : <span className="muted">No ID given</span>}
                <div className="muted">{f.momo_number ? `${f.momo_network || 'MoMo'} ${f.momo_number}` : 'No MoMo'}</div>
                {f.status === 'approved' && (
                  <div style={{ marginTop: '0.35rem' }}>
                    <label className="inline small"><input type="checkbox" checked={f.id_verified}
                      onChange={(e) => badges(f, { id_verified: e.target.checked })} /> Ghana Card seen in person</label>
                    <label className="inline small"><input type="checkbox" checked={f.references_checked}
                      onChange={(e) => badges(f, { references_checked: e.target.checked })} /> References checked</label>
                  </div>
                )}</td>
              <td data-label="Record" className="small"><Stars value={f.rating} count={f.ratings} /><div className="muted">{f.jobs_completed} jobs · since {fmtDate(f.created_at).split(',')[0]}</div></td>
              <td data-label="Status"><span className={`status status-${{ pending: 'new', approved: 'closed', paused: 'waiting_info', rejected: 'rejected' }[f.status]}`}>{f.status}</span></td>
              <td data-label="" className="nowrap">
                {f.status !== 'approved' && f.status !== 'rejected' && <button className="small primary" onClick={() => review(f, 'approved')}><Check size={15} /> Approve</button>}
                {f.status === 'approved' && <button className="small" onClick={() => review(f, 'paused')}><Pause size={15} /> Pause</button>}
                {f.status === 'pending' && <button className="small ghost" onClick={() => review(f, 'rejected')}><Ban size={15} /> Reject</button>}
                {f.status === 'rejected' && <button className="small" onClick={() => review(f, 'approved')}><Play size={15} /> Approve</button>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Jobs({ status }) {
  const [rows, setRows] = useState(null)
  const [open, setOpen] = useState(null)
  const [error, setError] = useState('')
  const load = useCallback(() => api(`/hire/admin/jobs${status ? `?status=${status}` : ''}`).then(setRows).catch((e) => setError(e.message)), [status])
  useEffect(() => { load() }, [load])
  const settle = async (job, outcome) => {
    const note = window.prompt(`How was it settled? (sent to the customer and fixer)`)
    if (!note) return
    try { await api(`/hire/admin/jobs/${job.id}/settle`, { method: 'POST', body: { outcome, note } }); setOpen(null); load() } catch (e) { setError(e.message) }
  }
  if (!rows) return <Loading />
  if (!rows.length) return <div className="card"><Empty title={status === 'disputed' ? 'No problems to settle' : 'No paid jobs yet'} /></div>
  return (
    <div className="card job-list">
      {error && <p className="error" role="alert">{error}</p>}
      {rows.map((j) => (
        <div key={j.id}>
          <button className="job-row" style={{ width: '100%', textAlign: 'left' }} onClick={() => setOpen(open === j.id ? null : j.id)} aria-expanded={open === j.id}>
            <SkillIcon code={j.skill} small />
            <div className="main"><strong>{j.title}</strong>
              <div className="small muted"><span translate="no">{j.code}</span> · {j.customer.name} · {j.location_text}</div>
              <div className="small muted">{j.fixer ? `Fixer: ${j.fixer.name}` : `${j.quotes.length} price(s)`} · {fmtDate(j.created_at)}</div></div>
            <div className="side"><JobStatusPill status={j.status} />{j.amount != null && <div className="small"><strong>{cedis(j.amount)}</strong></div>}
              {j.payment_status !== 'unpaid' && <div className="small muted">{j.payment_status.replace('_', ' ')}</div>}</div>
          </button>
          {open === j.id && (
            <div className="job-detail">
              <p style={{ whiteSpace: 'pre-wrap' }}>{j.description}</p>
              <p className="small muted">{j.job_type === 'inspection' ? 'Check first (inspection)' : 'Repair'}
                {j.source_ticket && <> · came from public report <span translate="no">{j.source_ticket}</span></>}</p>
              <p className="small muted">Customer phone {j.customer.phone}{j.platform_fee ? ` · platform fee ${cedis(j.platform_fee)}` : ''}</p>
              {j.reviews.map((r, i) => <p key={i} className="small">{r.direction === 'customer_to_fixer' ? 'Customer → fixer' : 'Fixer → customer'}: {r.rating}/5 {r.comment && `“${r.comment}”`}</p>)}
              <PhotoGrid photos={j.photos} pathFor={(p) => `/hire/admin/jobs/${j.id}/photos/${p.id}`} />
              <JobHistory events={j.events} />
              {j.status === 'disputed' && (
                <div className="row wrap">
                  <button className="primary small" onClick={() => settle(j, 'completed')}><Check size={15} /> Settle as completed</button>
                  <button className="small" onClick={() => settle(j, 'cancelled')}><Ban size={15} /> Settle as cancelled</button>
                </div>
              )}
            </div>
          )}
        </div>
      ))}
    </div>
  )
}

const TABS = [
  ['pending', 'Fixers to approve'], ['fixers', 'All fixers'], ['disputed', 'Problems'], ['jobs', 'All paid jobs'],
]

export default function HireAdmin() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') || 'pending'
  return (
    <section>
      <PageHead eyebrow={<><HandCoins size={14} /> Hire a fixer</>} title="Fixers and paid jobs"
        subtitle="Approve tradespeople before they can take jobs, follow paid work, and settle problems." />
      <div className="tabs" role="tablist" style={{ marginBottom: '1rem' }}>
        {TABS.map(([v, l]) => <button key={v} role="tab" aria-selected={tab === v} className={tab === v ? 'tab active' : 'tab'} onClick={() => setParams({ tab: v })}>{v === 'disputed' && <Scale size={15} />} {l}</button>)}
      </div>
      {tab === 'pending' && <Fixers status="pending" />}
      {tab === 'fixers' && <Fixers />}
      {tab === 'disputed' && <Jobs status="disputed" />}
      {tab === 'jobs' && <Jobs />}
    </section>
  )
}
