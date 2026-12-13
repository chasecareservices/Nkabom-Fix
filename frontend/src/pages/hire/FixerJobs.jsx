import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Briefcase, Coins, MapPin, Search, Star } from 'lucide-react'
import { api } from '../../api.js'
import { cedis, fmtDate } from '../../labels.js'
import { Empty, Loading, PageHead } from '../../components/ui.jsx'
import { JobStatusPill, SkillIcon } from './common.jsx'

function JobRow({ job }) {
  const q = job.my_quote
  return (
    <Link to={`/fixer/jobs/${job.id}`} className="job-row">
      <SkillIcon code={job.skill} small />
      <div className="main">
        <strong>{job.title}</strong>
        <div className="small muted"><MapPin size={12} style={{ verticalAlign: '-1px' }} /> {job.location_text}</div>
        <div className="small muted">{job.skill_name} · {fmtDate(job.created_at)}{job.preferred_time && ` · wants: ${job.preferred_time}`}</div>
      </div>
      <div className="side">
        {job.assigned_to_me ? <JobStatusPill status={job.status} />
          : q ? <span className={`badge ${q.status === 'declined' ? '' : 'gold'}`}>{q.status === 'pending' ? `Your price ${cedis(q.amount)}` : q.status === 'declined' ? 'Not chosen' : q.status}</span>
            : <span className="badge">{job.quote_count} price{job.quote_count === 1 ? '' : 's'}</span>}
        {job.budget_hint && !job.assigned_to_me && <div className="small muted">Budget {cedis(job.budget_hint)}</div>}
        {job.earnings != null && <div className="small"><strong>{cedis(job.earnings)}</strong></div>}
      </div>
    </Link>
  )
}

export default function FixerJobs() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') || 'open'
  const [me, setMe] = useState(null)
  const [jobs, setJobs] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => { api('/hire/fixer/me').then(setMe).catch((e) => setError(e.message)) }, [])
  useEffect(() => {
    setJobs(null); setError('')
    api(tab === 'open' ? '/hire/fixer/jobs/open' : '/hire/fixer/jobs/mine').then(setJobs).catch((e) => { setJobs([]); setError(e.message) })
  }, [tab])

  return (
    <section>
      <PageHead eyebrow={<><Briefcase size={14} /> Paid jobs</>} title={me ? `Hello, ${me.name.split(' ')[0]}` : 'Jobs'}
        subtitle="Send a price on jobs that match your skills. The customer chooses and pays you after the job." />
      {me && (
        <div className="kpis">
          <div className="kpi"><Briefcase size={18} className="kpi-icon" aria-hidden="true" /><div className="kpi-value">{me.jobs_completed}</div><div className="kpi-label">Jobs completed</div></div>
          <div className="kpi good"><Coins size={18} className="kpi-icon" aria-hidden="true" /><div className="kpi-value">{cedis(me.earned)}</div><div className="kpi-label">Earned so far</div></div>
          <div className="kpi"><Star size={18} className="kpi-icon" aria-hidden="true" /><div className="kpi-value">{me.rating ?? '—'}</div><div className="kpi-label">{me.ratings ? `Rating from ${me.ratings} customer${me.ratings === 1 ? '' : 's'}` : 'No ratings yet'}</div></div>
        </div>
      )}
      {me?.status === 'paused' && <p className="error" role="alert">Your account is paused{me.review_note ? `: ${me.review_note}` : ''}. Contact the coordinator.</p>}
      {me && me.skills.length === 0 && <p className="notice gold">Add your skills in <Link to="/fixer/profile">My profile</Link> to start seeing jobs.</p>}
      <div className="segmented" role="tablist" style={{ marginBottom: '1rem' }}>
        {[['open', 'New jobs near me'], ['mine', 'My jobs and prices']].map(([v, l]) => (
          <button key={v} role="tab" aria-selected={tab === v} className={tab === v ? 'on' : ''} onClick={() => setParams({ tab: v })}>{l}</button>
        ))}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {jobs === null ? <Loading /> : jobs.length === 0 ? (
        <div className="card"><Empty icon={Search} title={tab === 'open' ? 'No new jobs right now' : 'Nothing here yet'}>
          {tab === 'open' ? 'We message you on WhatsApp when a job matching your skills is posted.' : 'Jobs you send a price on appear here.'}
        </Empty></div>
      ) : (
        <div className="card job-list">{jobs.map((j) => <JobRow key={j.id} job={j} />)}</div>
      )}
    </section>
  )
}
