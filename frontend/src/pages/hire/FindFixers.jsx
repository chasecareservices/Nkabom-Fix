import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { MapPin, Search, Send, Users } from 'lucide-react'
import { api } from '../../api.js'
import { photoUrl } from '../../api.js'
import { Empty, Loading, PageHead } from '../../components/ui.jsx'
import { FixerAvatar, FixerFacts, SkillIcon, Stars, TrustBadges, loadSkills } from './common.jsx'

/** Public directory of approved fixers who chose to be listed. No contact details: residents post a job. */
export default function FindFixers() {
  const [params, setParams] = useSearchParams()
  const skill = params.get('skill') || ''
  const [skills, setSkills] = useState([])
  const [fixers, setFixers] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => { loadSkills().then(setSkills).catch(() => {}) }, [])
  useEffect(() => {
    setFixers(null)
    api(`/hire/fixers${skill ? `?skill=${encodeURIComponent(skill)}` : ''}`).then(setFixers).catch((e) => setError(e.message))
  }, [skill])

  return (
    <section>
      <PageHead eyebrow={<><Users size={14} /> Find a fixer</>} title="Approved fixers near you"
        subtitle="Every fixer here was checked by a coordinator. Look at their trades, checks and reviews, then post your job to get prices." />

      <div className="chips" role="group" aria-label="Filter by type of work" style={{ marginBottom: '1rem' }}>
        <button type="button" className={`chip ${!skill ? 'on' : ''}`} aria-pressed={!skill} onClick={() => setParams({})}>All</button>
        {skills.map((s) => (
          <button type="button" key={s.code} className={`chip ${skill === s.code ? 'on' : ''}`} aria-pressed={skill === s.code}
            onClick={() => setParams({ skill: s.code })}>{s.name}</button>
        ))}
      </div>

      {error && <p className="error" role="alert">{error}</p>}
      {!fixers && !error && <Loading />}
      {fixers && fixers.length === 0 && (
        <div className="card">
          <Empty title="No listed fixers for this yet">
            You can still post the job: approved fixers who do this work are told and send prices.
            <div style={{ marginTop: '0.75rem' }}><Link className="button primary" to={`/hire${skill ? `?skill=${skill}` : ''}`}><Send size={17} /> Post a job</Link></div>
          </Empty>
        </div>
      )}
      {fixers && fixers.length > 0 && (
        <ul className="fixer-directory" aria-label="Fixers">
          {fixers.map((f) => (
            <li key={f.id} className="card fixer-tile">
              {f.work_photos[0] && (
                <img className="tile-cover" src={photoUrl(f.work_photos[0].token)} width="480" height="270" loading="lazy" decoding="async"
                  alt={f.work_photos[0].caption ? `Work by ${f.name}: ${f.work_photos[0].caption}` : `Work by ${f.name}`} />
              )}
              <div className="fixer-card">
                <FixerAvatar fixer={f} />
                <div className="who">
                  <h2><Link to={`/fixers/${f.id}`}>{f.name}</Link></h2>
                  <div className="small muted">
                    <Stars value={f.rating} count={f.ratings} /> · {f.jobs_completed} job{f.jobs_completed === 1 ? '' : 's'} done
                  </div>
                  <TrustBadges fixer={f} />
                </div>
              </div>
              {f.area && <p className="small" style={{ margin: '0.6rem 0 0' }}><MapPin size={14} style={{ verticalAlign: '-2px' }} aria-hidden="true" /> {f.area}</p>}
              <FixerFacts fixer={f} />
              <div className="row wrap" style={{ gap: '0.3rem', margin: '0.6rem 0' }} aria-label="Trades">
                {f.skills.map((s) => <span key={s.code} title={s.name}><SkillIcon code={s.code} small /><span className="sr-only">{s.name}</span></span>)}
              </div>
              {f.reviews[0] && <p className="small muted fixer-quote">“{f.reviews[0].comment}”</p>}
              <Link className="button small" to={`/fixers/${f.id}`}><Search size={15} /> See profile</Link>
            </li>
          ))}
        </ul>
      )}
      <p className="small muted" style={{ marginTop: '1rem' }}>Are you a tradesperson? <Link to="/fixers/join">Join as a fixer</Link>.</p>
    </section>
  )
}
