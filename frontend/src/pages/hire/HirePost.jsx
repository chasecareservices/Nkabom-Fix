import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import {
  BadgeCheck, Banknote, Camera, CheckCircle2, ClipboardCheck, HandCoins, Info, LocateFixed, Lock, MapPin, Search, Send,
  ShieldCheck, Star, UserPlus, Users, Wrench, X,
} from 'lucide-react'
import { api } from '../../api.js'
import { SkillIcon, loadSkills } from './common.jsx'
import { jobKeyStore } from './jobKeys.js'

const EMPTY = {
  skill: '', title: '', description: '', location_text: '', latitude: null, longitude: null, preferred_time: '',
  budget_hint: '', customer_name: '', customer_phone: '', contact_preference: 'whatsapp', agree_terms: false,
  digital_address: '', job_type: 'repair', intake_answers: {}, source_ticket: null,
}
const ANSWERS = [['yes', 'Yes'], ['no', 'No'], ['not_sure', 'Not sure']]

export default function HirePost() {
  const nav = useNavigate()
  const [params] = useSearchParams()
  const fromTicket = /^[A-Z]{2,4}-[A-Z0-9]{4,10}$/i.test(params.get('from') || '') ? params.get('from').toUpperCase() : null
  const [skills, setSkills] = useState([])
  const [fixerName, setFixerName] = useState('')
  useEffect(() => {
    const id = params.get('fixer')
    if (id && /^\d+$/.test(id)) api(`/hire/fixers/${id}`).then((x) => setFixerName(x.name)).catch(() => {})
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const [f, setF] = useState({ ...EMPTY, source_ticket: fromTicket })
  const [photo, setPhoto] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [locating, setLocating] = useState(false)
  const preview = useMemo(() => (photo ? URL.createObjectURL(photo) : null), [photo])
  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview])
  useEffect(() => {
    loadSkills().then((list) => {
      setSkills(list)
      const wanted = list.find((s) => s.code === params.get('skill'))
      if (wanted) setF((x) => ({ ...x, skill: wanted.code, job_type: wanted.inspection ? 'inspection' : 'repair' }))
    }).catch((e) => setError(e.message))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const guide = skills.find((s) => s.code === f.skill)
  const chooseSkill = (code) => {
    const g = skills.find((s) => s.code === code)
    setF({ ...f, skill: code, intake_answers: {}, job_type: g?.inspection ? 'inspection' : 'repair' })
  }
  const answer = (q, a) => setF({ ...f, intake_answers: { ...f.intake_answers, [q]: a } })
  const myJobs = jobKeyStore.all()

  const locate = () => {
    if (!navigator.geolocation) return setError('Location is not available on this device. Describe the place instead.')
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      (p) => { setF((x) => ({ ...x, latitude: +p.coords.latitude.toFixed(5), longitude: +p.coords.longitude.toFixed(5) })); setLocating(false) },
      () => { setError('Could not get your location. Describe the place instead.'); setLocating(false) },
      { enableHighAccuracy: true, timeout: 15000 },
    )
  }

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    if (!f.skill) return setError('Choose the type of work.')
    if (f.title.trim().length < 4) return setError('Give the job a short title, e.g. “Kitchen tap leaking”.')
    if (f.description.trim().length < 10) return setError('Describe the job in a little more detail (at least 10 characters).')
    if (f.location_text.trim().length < 3) return setError('Say where the job is (area, house number or landmark).')
    if (!f.agree_terms) return setError('Please tick the box to agree.')
    setBusy(true)
    try {
      const res = await api('/hire/jobs', {
        method: 'POST',
        body: {
          ...f, budget_hint: f.budget_hint ? Number(f.budget_hint) : null, preferred_time: f.preferred_time || null,
          digital_address: f.digital_address.trim() || null,
          intake_answers: Object.keys(f.intake_answers).length ? f.intake_answers : null,
        },
      })
      jobKeyStore.set(res.code, res.key)
      if (photo) {
        const form = new FormData()
        form.append('file', photo)
        await api(`/hire/jobs/${res.code}/photos`, { method: 'POST', form, headers: { 'X-Job-Key': res.key } }).catch(() => {})
      }
      nav(`/hire/job/${res.code}?new=1#k=${res.key}`)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <section className="hire-hero">
        <div className="inner">
          <div>
            <div className="eyebrow light"><HandCoins size={14} /> Hire a fixer</div>
            <h1>Get a trusted local fixer for jobs at home</h1>
            <p>Leaking tap, borehole pump, roof leak, inverter fault, AC not cooling, septic tank overflowing? Post the
              job, compare itemised prices from approved fixers nearby, and pay only when you’re happy.</p>
            <ul className="hire-points">
              <li><BadgeCheck size={18} /> Every fixer is checked by a coordinator</li>
              <li><Banknote size={18} /> You choose the price. Extra costs need your approval first.</li>
              <li><Star size={18} /> Ratings from your neighbours</li>
            </ul>
          </div>
          <div className="hire-side">
            <img className="hire-photo" src="/images/plumber-and-electrician.webp" width="960" height="640" decoding="async"
              alt="A plumber fixing pipes under a sink, and an electrician in a hard hat working on a meter box." />
            <div className="small" style={{ opacity: 0.85 }}>Are you a plumber, electrician, mason or carpenter?</div>
            <Link to="/fixers" className="button"><Users size={18} /> Browse approved fixers</Link>
            <Link to="/fixers/join" className="button gold"><UserPlus size={18} /> Earn as a fixer</Link>
            <p className="small" style={{ opacity: 0.75, margin: 0 }}>Public problems like a burst street pipe or a dark
              streetlight are free to report: <Link to="/report" style={{ color: 'inherit' }}>report them here</Link>.</p>
          </div>
        </div>
      </section>

      <section className="narrow">
        {fixerName && (
          <div className="notice" role="status" style={{ marginBottom: '1rem' }}>
            <Info size={16} style={{ verticalAlign: '-3px' }} /> {fixerName} and other approved fixers for this work will be told
            about your job and can send prices. You choose who to hire.
          </div>
        )}
        {fromTicket && (
          <div className="notice" role="status" style={{ marginBottom: '1rem' }}>
            <Info size={16} style={{ verticalAlign: '-3px' }} /> Your report <strong translate="no">{fromTicket}</strong> is on
            private property, so the public team cannot fix it. Post it here and approved local fixers will send prices.
          </div>
        )}
        {myJobs.length > 0 && (
          <div className="notice" style={{ marginBottom: '1rem' }}>
            Your jobs on this phone:{' '}
            {myJobs.map((c) => <Link key={c} to={`/hire/job/${c}`} translate="no" style={{ marginRight: '0.6rem' }}>{c}</Link>)}
          </div>
        )}
        <form onSubmit={submit} className="card" noValidate>
          <fieldset>
            <legend><span className="step-num">1</span> What do you need done?</legend>
            <div className="choices">
              {skills.map((s) => (
                <label key={s.code} className={`choice ${f.skill === s.code ? 'selected' : ''}`}>
                  <input type="radio" name="skill" value={s.code} checked={f.skill === s.code} onChange={() => chooseSkill(s.code)} />
                  <SkillIcon code={s.code} small />{s.name}
                  {f.skill === s.code && <CheckCircle2 size={18} className="check" aria-hidden="true" />}
                </label>
              ))}
            </div>
            {guide && (guide.checks.length > 0 || guide.tip) && (
              <div className="intake-guide">
                <h3><ClipboardCheck size={18} aria-hidden="true" /> Quick checks</h3>
                <p className="small muted">Your answers help the fixer price it properly. Answer what you can.</p>
                {guide.checks.map((q) => (
                  <div key={q} className="intake-q">
                    <span id={`q-${q}`}>{q}</span>
                    <div className="segmented" role="radiogroup" aria-labelledby={`q-${q}`}>
                      {ANSWERS.map(([v, l]) => (
                        <button type="button" key={v} role="radio" aria-checked={f.intake_answers[q] === v}
                          className={f.intake_answers[q] === v ? 'on' : ''} onClick={() => answer(q, v)}>{l}</button>
                      ))}
                    </div>
                  </div>
                ))}
                {guide.tip && <p className="intake-tip"><Info size={15} aria-hidden="true" /> {guide.tip}</p>}
              </div>
            )}
            {guide && (
              <div style={{ marginTop: '1rem' }}>
                <div className="small" style={{ fontWeight: 600, color: 'var(--ink-2)', marginBottom: '0.35rem' }} id="jobtype">
                  What kind of price do you want?</div>
                <div className="choices two" role="radiogroup" aria-labelledby="jobtype">
                  <label className={`choice ${f.job_type === 'inspection' ? 'selected' : ''}`}>
                    <input type="radio" name="job_type" value="inspection" checked={f.job_type === 'inspection'} onChange={set('job_type')} />
                    <Search size={18} aria-hidden="true" />
                    <span>Check first<span className="hint">Pay a small fee for the fixer to find the real cause, then get a repair price.</span></span>
                  </label>
                  <label className={`choice ${f.job_type === 'repair' ? 'selected' : ''}`}>
                    <input type="radio" name="job_type" value="repair" checked={f.job_type === 'repair'} onChange={set('job_type')} />
                    <Wrench size={18} aria-hidden="true" />
                    <span>Fixed price for the repair<span className="hint">Best when you know what is wrong.</span></span>
                  </label>
                </div>
                {guide.inspection && <p className="small muted" style={{ marginTop: '0.4rem' }}>For {guide.name.toLowerCase()}, the
                  cause is often hidden, so we suggest a check first.</p>}
              </div>
            )}
          </fieldset>

          <fieldset>
            <legend><span className="step-num">2</span> Describe the job</legend>
            <label>Short title<input value={f.title} onChange={set('title')} maxLength={120} placeholder="e.g. Kitchen tap leaking" /></label>
            <label>Details<textarea value={f.description} onChange={set('description')} rows={3} maxLength={2000}
              placeholder="What is wrong? Anything the fixer should bring or know?" /></label>
            <div className="grid-2">
              <label>When suits you? <span className="optional">(optional)</span>
                <input value={f.preferred_time} onChange={set('preferred_time')} maxLength={120} placeholder="e.g. Saturday morning" /></label>
              <label>Your budget, GH₵ <span className="optional">(optional)</span>
                <input value={f.budget_hint} onChange={set('budget_hint')} inputMode="decimal" placeholder="e.g. 150" /></label>
            </div>
            <div style={{ marginTop: '0.25rem' }}>
              {photo ? (
                <div className="photo-preview">
                  {preview && <img src={preview} alt="Selected photo" />}
                  <span className="small" style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis' }}>{photo.name}</span>
                  <button type="button" className="small ghost" onClick={() => setPhoto(null)}><X size={16} /> Remove</button>
                </div>
              ) : (
                <label className="dropzone">
                  <span className="icon-chip sm"><Camera size={18} /></span>
                  <span>Add a photo <span className="optional">(optional)</span><span className="hint">Helps fixers give an accurate price</span></span>
                  <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setPhoto(e.target.files[0] || null)} />
                </label>
              )}
            </div>
          </fieldset>

          <fieldset>
            <legend><span className="step-num">3</span> Where?</legend>
            <label>Area and landmark<input value={f.location_text} onChange={set('location_text')} maxLength={300}
              placeholder="e.g. Kotobabi, near the Methodist chapel" /></label>
            <label>GhanaPost GPS address <span className="optional">(optional)</span>
              <input value={f.digital_address} onChange={set('digital_address')} maxLength={20} placeholder="e.g. GA-183-8164"
                autoCapitalize="characters" translate="no" /></label>
            <span className="hint"><Lock size={12} style={{ verticalAlign: '-1px' }} /> Fixers see the area and landmark when pricing. Your exact location is only shared with the fixer you choose.</span>
            <button type="button" onClick={locate} disabled={locating} style={{ width: '100%', marginTop: '0.75rem' }}>
              {locating ? <><span className="spinner" aria-hidden="true" /> Finding you…</>
                : <><LocateFixed size={19} /> {f.latitude ? 'Update my exact location' : 'Add my exact location (optional)'}</>}
            </button>
            {f.latitude && <div className="location-box"><MapPin size={20} /><span>Location added<span className="hint" style={{ margin: 0 }}>{f.latitude}, {f.longitude}</span></span></div>}
          </fieldset>

          <fieldset>
            <legend><span className="step-num">4</span> Your details</legend>
            <div className="grid-2">
              <label>Your name<input value={f.customer_name} onChange={set('customer_name')} maxLength={120} autoComplete="name" /></label>
              <label>Phone number<input value={f.customer_phone} onChange={set('customer_phone')} inputMode="tel" maxLength={30} autoComplete="tel" placeholder="e.g. 024 123 4567" /></label>
            </div>
            <div style={{ marginBottom: '1rem' }}>
              <div className="small" style={{ fontWeight: 600, color: 'var(--ink-2)', marginBottom: '0.35rem' }}>Send me prices by</div>
              <div className="segmented" role="radiogroup" aria-label="Send me prices by">
                {[['whatsapp', 'WhatsApp'], ['sms', 'SMS']].map(([v, l]) => (
                  <button type="button" key={v} role="radio" aria-checked={f.contact_preference === v}
                    className={f.contact_preference === v ? 'on' : ''} onClick={() => setF({ ...f, contact_preference: v })}>{l}</button>
                ))}
              </div>
            </div>
            <label className="inline"><input type="checkbox" checked={f.agree_terms} onChange={set('agree_terms')} />
              I agree that my name, phone number and location are shared with the fixer I choose.</label>
          </fieldset>

          {error && <p className="error" role="alert">{error}</p>}
          <button type="submit" className="primary big" disabled={busy}>
            {busy ? <><span className="spinner" aria-hidden="true" /> Posting…</> : <><Send size={19} /> Post job and get prices</>}
          </button>
          <p className="small muted" style={{ marginTop: '0.75rem', textAlign: 'center' }}>
            <ShieldCheck size={13} style={{ verticalAlign: '-2px' }} /> Free to post. You pay the fixer you choose, after the job.
          </p>
        </form>
      </section>
    </>
  )
}
