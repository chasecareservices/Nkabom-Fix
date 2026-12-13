import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { BadgeCheck, CheckCircle2, Clock, Coins, Lock, MessageCircle, Star, UserPlus } from 'lucide-react'
import { api } from '../../api.js'
import { SkillIcon, loadSkills } from './common.jsx'

const EMPTY = {
  name: '', phone: '', email: '', password: '', skills: [], zone_ids: [], area_text: '', bio: '', momo_number: '',
  momo_network: '', id_type: '', id_last4: '', public_profile: true, agree_terms: false,
}

export default function FixerJoin() {
  const [skills, setSkills] = useState([])
  const [zones, setZones] = useState([])
  const [f, setF] = useState(EMPTY)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(null)
  useEffect(() => {
    loadSkills().then(setSkills).catch((e) => setError(e.message))
    api('/config/zones').then(setZones).catch(() => {})
  }, [])
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const toggle = (k, v) => setF({ ...f, [k]: f[k].includes(v) ? f[k].filter((x) => x !== v) : [...f[k], v] })

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    if (!f.skills.length) return setError('Choose at least one skill.')
    if (f.password.length < 12) return setError('Choose a password of at least 12 characters.')
    if (!f.agree_terms) return setError('Please agree to the fixer terms.')
    setBusy(true)
    try {
      const body = { ...f }
      for (const k of ['momo_number', 'momo_network', 'id_type', 'id_last4', 'area_text', 'bio', 'email']) if (!body[k]) body[k] = null
      setDone(await api('/hire/fixers/signup', { method: 'POST', body }))
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  if (done) {
    return (
      <section className="narrow">
        <div className="card success-card" style={{ textAlign: 'center' }}>
          <span className="icon-chip" style={{ margin: '0 auto 1rem', width: 64, height: 64 }}><CheckCircle2 size={34} /></span>
          <h1>Thank you, {f.name.split(' ')[0]}!</h1>
          <p className="muted">{done.message}</p>
          <p className="small">Once approved, sign in with your phone number <strong translate="no">{f.phone}</strong> and your password.</p>
          <Link to="/" className="button">Back to home</Link>
        </div>
      </section>
    )
  }

  return (
    <section className="narrow">
      <div className="page-head">
        <div>
          <div className="eyebrow"><UserPlus size={14} /> Join as a fixer</div>
          <h1>Earn money fixing things in your neighbourhood</h1>
          <p>Get paid jobs from residents nearby, sent straight to your WhatsApp. You set your own price.</p>
        </div>
      </div>
      <img className="photo-banner" src="/images/fixer-handshake.webp" width="626" height="417" decoding="async"
        alt="A smiling tradeswoman in a hard hat and safety vest shaking hands with a customer." />
      <div className="benefits">
        <div><MessageCircle size={20} /><span><strong>Jobs on WhatsApp</strong>New jobs that match your skills</span></div>
        <div><Coins size={20} /><span><strong>Your price</strong>Send a price; the customer chooses</span></div>
        <div><Star size={20} /><span><strong>Build your name</strong>Good ratings bring more work</span></div>
      </div>

      <form onSubmit={submit} className="card" noValidate>
        <fieldset>
          <legend><span className="step-num">1</span> About you</legend>
          <div className="grid-2">
            <label>Full name<input value={f.name} onChange={set('name')} maxLength={120} autoComplete="name" /></label>
            <label>Phone number (WhatsApp)<input value={f.phone} onChange={set('phone')} inputMode="tel" maxLength={30} autoComplete="tel" placeholder="e.g. 024 123 4567" /></label>
          </div>
          <label>Email <span className="optional">(optional: we also email you when you are approved and about jobs)</span>
            <input type="email" value={f.email} onChange={set('email')} maxLength={200} autoComplete="email" inputMode="email" placeholder="e.g. kofi@gmail.com" /></label>
          <label>Password<input type="password" value={f.password} onChange={set('password')} autoComplete="new-password" minLength={12} />
            <span className="hint">At least 12 characters. You sign in with your phone number and this password.</span></label>
        </fieldset>

        <fieldset>
          <legend><span className="step-num">2</span> What work do you do?</legend>
          <div className="choices">
            {skills.map((s) => {
              const on = f.skills.includes(s.code)
              return (
                <label key={s.code} className={`choice ${on ? 'selected' : ''}`}>
                  <input type="checkbox" checked={on} onChange={() => toggle('skills', s.code)} />
                  <SkillIcon code={s.code} small />{s.name}
                  {on && <CheckCircle2 size={18} className="check" aria-hidden="true" />}
                </label>
              )
            })}
          </div>
          <label style={{ marginTop: '1rem' }}>Where do you work?<input value={f.area_text} onChange={set('area_text')} maxLength={200} placeholder="e.g. Nima, Kotobabi and Maamobi" /></label>
          {zones.length > 1 && (
            <div className="chips" style={{ marginBottom: '1rem' }}>
              {zones.map((z) => (
                <button type="button" key={z.id} className={`chip ${f.zone_ids.includes(z.id) ? 'on' : ''}`} onClick={() => toggle('zone_ids', z.id)}>{z.name}</button>
              ))}
            </div>
          )}
          <label>About your work <span className="optional">(optional)</span>
            <textarea rows={2} value={f.bio} onChange={set('bio')} maxLength={1000} placeholder="e.g. 10 years as a plumber, own tools, trained at Accra Technical" /></label>
          <label className="inline"><input type="checkbox" checked={f.public_profile} onChange={set('public_profile')} />
            Show my profile on the public <Link to="/fixers">Find a fixer</Link> page once I am approved (first name and last initial,
            area, trades and reviews; never my phone number). You can change this later.</label>
        </fieldset>

        <fieldset>
          <legend><span className="step-num">3</span> Checks and payment <span className="optional">(helps you get approved faster)</span></legend>
          <div className="grid-2">
            <label>ID type
              <select value={f.id_type} onChange={set('id_type')}>
                <option value="">Choose…</option>
                <option value="ghana_card">Ghana Card</option>
                <option value="voter_id">Voter ID</option>
                <option value="passport">Passport</option>
                <option value="trade_cert">Trade certificate</option>
              </select>
            </label>
            <label>Last 4 characters of the ID<input value={f.id_last4} onChange={set('id_last4')} maxLength={4} placeholder="e.g. 123X" /></label>
            <label>Mobile money number<input value={f.momo_number} onChange={set('momo_number')} inputMode="tel" maxLength={30} placeholder="For future payouts" /></label>
            <label>Network
              <select value={f.momo_network} onChange={set('momo_network')}>
                <option value="">Choose…</option>
                <option value="mtn">MTN MoMo</option>
                <option value="telecel">Telecel Cash</option>
                <option value="airteltigo">AirtelTigo Money</option>
              </select>
            </label>
          </div>
          <span className="hint"><Lock size={12} style={{ verticalAlign: '-1px' }} /> We never ask for your full ID number. A coordinator may call you to check your ID in person.</span>
        </fieldset>

        <fieldset>
          <legend><span className="step-num">4</span> Fixer terms</legend>
          <ul className="small terms">
            <li><BadgeCheck size={14} /> Only send prices for work you can do safely and well.</li>
            <li><Clock size={14} /> Arrive when you said, or tell the customer early.</li>
            <li><Lock size={14} /> Use customers’ details only for their job.</li>
            <li><Star size={14} /> Accounts with repeated no-shows or poor ratings can be paused.</li>
          </ul>
          <label className="inline"><input type="checkbox" checked={f.agree_terms} onChange={set('agree_terms')} /> I agree to these terms.</label>
        </fieldset>

        {error && <p className="error" role="alert">{error}</p>}
        <button type="submit" className="primary big" disabled={busy}>
          {busy ? <><span className="spinner" aria-hidden="true" /> Sending…</> : <><UserPlus size={19} /> Send my application</>}
        </button>
        <p className="small muted" style={{ marginTop: '0.75rem', textAlign: 'center' }}>Already approved? <Link to="/login">Sign in</Link></p>
      </form>
    </section>
  )
}
