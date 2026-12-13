import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Camera, CheckCircle2, ImagePlus, Save, Trash2, UserRound } from 'lucide-react'
import { api, photoUrl } from '../../api.js'
import { Loading, PageHead } from '../../components/ui.jsx'
import { FixerAvatar, SkillIcon, Stars, loadSkills } from './common.jsx'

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
        momo_number: '', momo_network: m.momo_network || '', public_profile: !!m.public_profile,
        years_experience: m.years_experience ?? '', languages: m.languages || '', email: m.email || '' })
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
      for (const k of ['alert_phone', 'momo_number', 'momo_network', 'area_text', 'bio', 'languages', 'email']) if (!body[k]) body[k] = null
      body.years_experience = body.years_experience === '' ? null : Number(body.years_experience)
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
          <label>About your work <span className="optional">(what you do best, tools you have, training)</span>
            <textarea rows={3} value={f.bio} onChange={set('bio')} maxLength={1000} /></label>
          <div className="grid-2">
            <label>Years of experience
              <input type="number" min={0} max={60} inputMode="numeric" value={f.years_experience} onChange={set('years_experience')} /></label>
            <label>Languages you speak <span className="optional">(e.g. English, Twi, Ga)</span>
              <input value={f.languages} onChange={set('languages')} maxLength={200} /></label>
          </div>
          <label className="inline"><input type="checkbox" checked={f.public_profile}
            onChange={(e) => setF({ ...f, public_profile: e.target.checked })} />
            Show my profile on the public Find a fixer page (first name and last initial, area, trades, ratings and reviews;
            never your phone number)</label>
          {f.public_profile && me.status === 'approved' && <Link className="small" to={`/fixers/${me.id}`}>See my public profile</Link>}
        </fieldset>
        <fieldset>
          <legend>Phone and payouts</legend>
          <label>Email for account and job messages <span className="optional">(optional)</span>
            <input type="email" value={f.email} onChange={set('email')} maxLength={200} autoComplete="email" inputMode="email" /></label>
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
      <MyPhotos me={me} setMe={setMe} />
    </section>
  )
}

/** Phone photos are often 4 to 10 MB: shrink them in the browser first so uploads work on slow data.
 *  The server re-encodes them again and drops all hidden details (like the GPS position). */
async function shrink(file, maxSide = 2000) {
  if (!file.type.startsWith('image/') || typeof createImageBitmap !== 'function') return file
  try {
    const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' })
    const scale = Math.min(1, maxSide / Math.max(bmp.width, bmp.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(bmp.width * scale); canvas.height = Math.round(bmp.height * scale)
    canvas.getContext('2d').drawImage(bmp, 0, 0, canvas.width, canvas.height)
    const blob = await new Promise((ok) => canvas.toBlob(ok, 'image/jpeg', 0.88))
    return blob ? new File([blob], 'photo.jpg', { type: 'image/jpeg' }) : file
  } catch { return file }
}

const MAX_WORK = 8

function MyPhotos({ me, setMe }) {
  const [caption, setCaption] = useState('')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')

  const upload = async (kind, file) => {
    if (!file) return
    setBusy(kind); setError(''); setMsg('')
    try {
      const form = new FormData()
      form.append('kind', kind)
      if (kind === 'work' && caption.trim()) form.append('caption', caption.trim())
      form.append('file', await shrink(file))
      setMe(await api('/hire/fixer/me/photos', { method: 'POST', form }))
      if (kind === 'work') setCaption('')
      setMsg(kind === 'avatar' ? 'Profile picture saved.' : 'Work photo added.')
    } catch (err) { setError(err.message) } finally { setBusy('') }
  }
  const remove = async (p) => {
    if (!window.confirm('Remove this photo?')) return
    setBusy('remove'); setError(''); setMsg('')
    try { setMe(await api(`/hire/fixer/me/photos/${p.id}`, { method: 'DELETE' })); setMsg('Photo removed.') }
    catch (err) { setError(err.message) } finally { setBusy('') }
  }

  return (
    <div className="card" style={{ marginTop: '1rem' }}>
      <h2 className="h3">Your photos</h2>
      <p className="small muted">Customers see these with your prices and on your public profile. Clear photos win more jobs.
        We remove hidden details from every photo (like the place it was taken) before showing it.</p>

      <div className="fixer-card" style={{ margin: '1rem 0' }}>
        <FixerAvatar fixer={me} big />
        <div className="who">
          <strong>Profile picture</strong>
          <p className="small muted" style={{ margin: '0.2rem 0 0.5rem' }}>A clear photo of your face, smiling, in good light. No sunglasses, no logos of other companies.</p>
          <label className="button small file-button">
            <Camera size={16} aria-hidden="true" /> {busy === 'avatar' ? 'Uploading…' : me.avatar ? 'Change picture' : 'Add picture'}
            <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" disabled={!!busy}
              onChange={(e) => { upload('avatar', e.target.files[0]); e.target.value = '' }} />
          </label>
          {me.avatar && <button type="button" className="small link-button" disabled={!!busy} onClick={() => remove(me.avatar)}>Remove</button>}
        </div>
      </div>

      <h3 className="h3" style={{ fontSize: '1rem' }}>Pictures of your work <span className="muted small">({me.work_photos.length} of {MAX_WORK})</span></h3>
      <p className="small muted">Show finished jobs: before and after, neat wiring, a tiled floor. Only your own work. No faces of customers, house numbers or car plates.</p>
      {me.work_photos.length > 0 && (
        <ul className="work-gallery editable">
          {me.work_photos.map((p) => (
            <li key={p.id}>
              <img src={photoUrl(p.token)} alt={p.caption || 'Work photo'} width="320" height="240" loading="lazy" />
              {p.caption && <span className="small">{p.caption}</span>}
              <button type="button" className="small danger-link" disabled={!!busy} onClick={() => remove(p)}>
                <Trash2 size={14} aria-hidden="true" /> Remove</button>
            </li>
          ))}
        </ul>
      )}
      {me.work_photos.length < MAX_WORK && (
        <div className="row wrap" style={{ gap: '0.5rem', alignItems: 'flex-end', marginTop: '0.5rem' }}>
          <label style={{ flex: '1 1 14rem', margin: 0 }}>What the photo shows <span className="optional">(optional)</span>
            <input value={caption} onChange={(e) => setCaption(e.target.value)} maxLength={200} placeholder="e.g. New water tank and pipes, Teshie" /></label>
          <label className="button file-button">
            <ImagePlus size={17} aria-hidden="true" /> {busy === 'work' ? 'Uploading…' : 'Add work photo'}
            <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" disabled={!!busy}
              onChange={(e) => { upload('work', e.target.files[0]); e.target.value = '' }} />
          </label>
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {msg && <p className="notice" role="status">{msg}</p>}
    </div>
  )
}
