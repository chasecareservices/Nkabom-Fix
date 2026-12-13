import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, Save, UserRound } from 'lucide-react'
import { api } from '../../api.js'
import { Loading, PageHead } from '../../components/ui.jsx'
import { SkillIcon, Stars, loadSkills } from './common.jsx'

export default function FixerProfile() {
  const [me, setMe] = useState(null)
  const [skills, setSkills] = useState([])
  const [zones, setZones] = useState([])
  const [f, setF] = useState(null)
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    loadSkills().then(setSkills)
    api('/config/zones').then(setZones).catch(() => {})
    api('/hire/fixer/me').then((m) => {
      setMe(m)
      setF({ skills: m.skills, zone_ids: m.zone_ids, area_text: m.area_text || '', bio: m.bio || '', alert_phone: m.alert_phone || '',
        momo_number: '', momo_network: m.momo_network || '', public_profile: !!m.public_profile })
    }).catch((e) => setError(e.message))
  }, [])
  if (!f) return error ? <p className="error" role="alert">{error}</p> : <Loading />
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const toggle = (k, v) => setF({ ...f, [k]: f[k].includes(v) ? f[k].filter((x) => x !== v) : [...f[k], v] })

  const save = async (e) => {
    e.preventDefault()
    setBusy(true); setMsg(''); setError('')
    try {
      const body = { ...f }
      for (const k of ['alert_phone', 'momo_number', 'momo_network', 'area_text', 'bio']) if (!body[k]) body[k] = null
      setMe(await api('/hire/fixer/me', { method: 'PUT', body }))
      setF({ ...f, momo_number: '' })
      setMsg('Saved.')
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <section className="narrow">
      <PageHead eyebrow={<><UserRound size={14} /> My profile</>} title={me.name}
        subtitle={<><Stars value={me.rating} count={me.ratings} /> · {me.jobs_completed} jobs completed · account {me.status}</>} />
      <form className="card" onSubmit={save}>
        <fieldset>
          <legend>Skills: you get jobs for these</legend>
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
        </fieldset>
        <fieldset>
          <legend>Where you work</legend>
          <label>Areas<input value={f.area_text} onChange={set('area_text')} maxLength={200} /></label>
          {zones.length > 1 && (
            <div className="chips">
              {zones.map((z) => <button type="button" key={z.id} className={`chip ${f.zone_ids.includes(z.id) ? 'on' : ''}`} onClick={() => toggle('zone_ids', z.id)}>{z.name}</button>)}
              <span className="hint">None selected = all zones</span>
            </div>
          )}
          <label>About your work<textarea rows={2} value={f.bio} onChange={set('bio')} maxLength={1000} /></label>
          <label className="inline"><input type="checkbox" checked={f.public_profile}
            onChange={(e) => setF({ ...f, public_profile: e.target.checked })} />
            Show my profile on the public Find a fixer page (first name and last initial, area, trades, ratings and reviews;
            never your phone number)</label>
          {f.public_profile && me.status === 'approved' && <Link className="small" to={`/fixers/${me.id}`}>See my public profile</Link>}
        </fieldset>
        <fieldset>
          <legend>Phone and payouts</legend>
          <label>WhatsApp number for job alerts <span className="optional">(if different from {me.phone})</span>
            <input value={f.alert_phone} onChange={set('alert_phone')} inputMode="tel" maxLength={30} /></label>
          <div className="grid-2">
            <label>New mobile money number <span className="optional">{me.momo_number ? `(current ${me.momo_number})` : ''}</span>
              <input value={f.momo_number} onChange={set('momo_number')} inputMode="tel" maxLength={30} /></label>
            <label>Network
              <select value={f.momo_network} onChange={set('momo_network')}>
                <option value="">Choose…</option><option value="mtn">MTN MoMo</option><option value="telecel">Telecel Cash</option><option value="airteltigo">AirtelTigo Money</option>
              </select>
            </label>
          </div>
        </fieldset>
        {error && <p className="error" role="alert">{error}</p>}
        {msg && <p className="notice" role="status">{msg}</p>}
        <button className="primary" disabled={busy || !f.skills.length}><Save size={17} /> Save</button>
      </form>
    </section>
  )
}
