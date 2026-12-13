import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { AlertTriangle, ArrowLeft, CalendarDays, MapPin, Send, ShieldCheck } from 'lucide-react'
import { api } from '../../api.js'
import { Loading } from '../../components/ui.jsx'
import { FixerAvatar, FixerFacts, SkillIcon, Stars, TrustBadges, WorkGallery } from './common.jsx'

export default function FixerPublic() {
  const { id } = useParams()
  const [f, setF] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => { api(`/hire/fixers/${id}`).then(setF).catch((e) => setError(e.message)) }, [id])

  if (error) {
    return (
      <section className="narrow card empty">
        <AlertTriangle size={36} /><h1>Fixer not found</h1><p>{error}</p>
        <Link to="/fixers" className="button">See all fixers</Link>
      </section>
    )
  }
  if (!f) return <Loading />
  const first = f.name.split(' ')[0]
  return (
    <section className="narrow">
      <Link to="/fixers" className="back"><ArrowLeft size={16} /> All fixers</Link>
      <div className="card">
        <div className="fixer-card">
          <FixerAvatar fixer={f} big />
          <div className="who">
            <h1 style={{ margin: 0, fontSize: '1.5rem' }}>{f.name}</h1>
            <div className="small muted"><Stars value={f.rating} count={f.ratings} /> · {f.jobs_completed} job{f.jobs_completed === 1 ? '' : 's'} done on Nkabom Fix</div>
            <TrustBadges fixer={f} />
          </div>
        </div>
        <dl className="facts">
          {f.area && <><dt><MapPin size={14} aria-hidden="true" /> Works in</dt><dd>{f.area}</dd></>}
          {f.member_since && <><dt><CalendarDays size={14} aria-hidden="true" /> Joined</dt><dd>{f.member_since}</dd></>}
        </dl>
        <FixerFacts fixer={f} />
        {f.bio && <p style={{ whiteSpace: 'pre-wrap' }}>{f.bio}</p>}

        {f.work_photos.length > 0 && (
          <div className="subform">
            <h2 className="h3">{first}’s work</h2>
            <WorkGallery photos={f.work_photos} name={first} />
          </div>
        )}

        <div className="subform">
          <h2 className="h3">Trades</h2>
          <ul className="skill-list">
            {f.skills.map((s) => (
              <li key={s.code}>
                <SkillIcon code={s.code} small /> <span>{s.name}</span>
                <Link className="button small" to={`/hire?skill=${s.code}&fixer=${f.id}`}><Send size={15} /> Get prices</Link>
              </li>
            ))}
          </ul>
          <p className="small muted">When you post a job, {first} and other approved fixers for that work are told and can send you a price.
            You choose who to hire. Contact details are shared only after you choose.</p>
        </div>

        <div className="subform">
          <h2 className="h3">What customers said</h2>
          {f.reviews.length === 0 ? <p className="small muted">No written reviews yet.</p> : (
            <ul className="review-list">
              {f.reviews.map((r, i) => (
                <li key={i}><Stars value={r.rating} /> <span className="small muted">{r.month}</span><p>“{r.comment}”</p></li>
              ))}
            </ul>
          )}
        </div>
        <p className="small muted"><ShieldCheck size={14} style={{ verticalAlign: '-2px' }} aria-hidden="true" /> Badges mean a coordinator saw the
          fixer’s Ghana Card in person or spoke to people they worked for. Always check the work before you pay.</p>
      </div>
    </section>
  )
}
