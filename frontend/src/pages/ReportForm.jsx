import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle, Camera, Check, CheckCircle2, ClipboardPen, CloudOff, Copy, LocateFixed, Lock, MapPin, Plus, Search, Send,
  UserRoundCheck, X,
} from 'lucide-react'
import { api, submitReport } from '../api.js'
import { offlineSupported, queueReport, randomId } from '../offline.js'
import { CategoryIcon } from '../components/ui.jsx'

const EMPTY = {
  category_code: '',
  description: '',
  location_text: '',
  latitude: '',
  longitude: '',
  reporter_contact: '',
  contact_preference: 'whatsapp',
  consent: false,
  consent_recorded: 'not_recorded',
  zone_code: '',
}

/** Resident web form (mode="resident") and steward proxy form (mode="steward"). */
export default function ReportForm({ mode }) {
  const steward = mode === 'steward'
  const [cats, setCats] = useState([])
  const [zones, setZones] = useState([])
  const [f, setF] = useState(EMPTY)
  const [photo, setPhoto] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const [queued, setQueued] = useState(false)
  const [locating, setLocating] = useState(false)
  const [copied, setCopied] = useState(false)
  const preview = useMemo(() => (photo ? URL.createObjectURL(photo) : null), [photo])
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])

  useEffect(() => {
    // Without signal these come from the copy saved on the phone (see public/sw.js).
    api('/config/categories').then(setCats).catch((e) => setError(e.message))
    api('/config/zones').then((z) => {
      setZones(z)
      if (z.length === 1) setF((p) => ({ ...p, zone_code: z[0].code }))
    })
  }, [])

  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  const useMyLocation = () => {
    if (!navigator.geolocation) return setError('Location is not available on this device. Describe a landmark instead.')
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setF((p) => ({ ...p, latitude: pos.coords.latitude.toFixed(6), longitude: pos.coords.longitude.toFixed(6) }))
        setLocating(false)
      },
      () => {
        setError('Could not get your location. Describe a nearby landmark instead.')
        setLocating(false)
      },
      { enableHighAccuracy: true, timeout: 15000 },
    )
  }

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    if (!f.category_code) return setError('Choose what kind of problem it is.')
    if (!f.latitude && !f.location_text.trim()) return setError('Share your location or describe a nearby landmark.')
    if (f.description.trim().length < 3) return setError('Add a few words describing the problem.')
    if (steward && !f.zone_code) return setError('Choose the zone.')
    const data = {
      category_code: f.category_code,
      description: f.description,
      location_text: f.location_text || null,
      latitude: f.latitude ? Number(f.latitude) : null,
      longitude: f.longitude ? Number(f.longitude) : null,
      reporter_contact: f.reporter_contact || null,
      contact_preference: f.reporter_contact ? f.contact_preference : null,
    }
    if (steward) Object.assign(data, { zone_code: f.zone_code, consent_recorded: f.consent_recorded })
    else {
      data.consent_given = Boolean(f.reporter_contact) && f.consent
      if (!f.latitude && f.zone_code) data.zone_code = f.zone_code
    }
    // Same id if it is sent again later: the server keeps the report once.
    data.client_ref = randomId('r')
    const path = steward ? '/steward/reports' : '/reports'
    const reset = () => {
      setF({ ...EMPTY, zone_code: f.zone_code })
      setPhoto(null)
    }
    const keepForLater = async () => {
      const label = cats.find((c) => c.code === f.category_code)?.name || 'Report'
      await queueReport(path, data, photo, label)
      reset()
      setQueued(true)
      window.scrollTo(0, 0)
    }
    setBusy(true)
    try {
      if (offlineSupported && navigator.onLine === false) await keepForLater()
      else {
        setResult(await submitReport(path, data, photo))
        reset()
      }
    } catch (err) {
      if (err.network && offlineSupported) {
        try { await keepForLater() } catch { setError(err.message) }
      } else setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const copy = () => navigator.clipboard?.writeText(result.tracking_id).then(() => setCopied(true))

  if (queued) {
    return (
      <section className="narrow">
        <div className="card" style={{ textAlign: 'center' }}>
          <span className="icon-chip" style={{ margin: '0 auto 1rem', width: 64, height: 64, borderRadius: 20 }}>
            <CloudOff size={32} />
          </span>
          <h1>Saved on your phone</h1>
          <p className="muted">There’s no signal right now, so your report is waiting on this phone. It will be sent
            automatically as soon as you’re back online. You don’t need to fill in the form again.</p>
          <p className="small muted">Your tracking number will appear at the top of this website once it has been sent.
            Open Nkabom Fix again when you have signal if you close the page.</p>
          <div className="row wrap" style={{ justifyContent: 'center', marginTop: '1.25rem' }}>
            <button onClick={() => setQueued(false)}><Plus size={18} /> Report another problem</button>
          </div>
        </div>
      </section>
    )
  }

  if (result) {
    return (
      <section className="narrow">
        <div className="card" style={{ textAlign: 'center' }}>
          <span className="icon-chip" style={{ margin: '0 auto 1rem', width: 64, height: 64, borderRadius: 20 }}>
            <CheckCircle2 size={34} />
          </span>
          <h1>{result.attached_to_existing ? 'Already reported, thank you' : 'Report received'}</h1>
          <p className="muted">{result.attached_to_existing
            ? 'Someone reported this problem already. Your report was added to it, which raises its priority.'
            : 'Your report has been logged. A coordinator will send it to the team responsible.'}</p>
          <div className="tracking-card">
            <div style={{ textAlign: 'left' }}>
              <div className="small muted">Your tracking number</div>
              <p className="tracking" translate="no">{result.tracking_id}</p>
            </div>
            <button type="button" className="small" onClick={copy}>
              {copied ? <><Check size={16} /> Copied</> : <><Copy size={16} /> Copy</>}
            </button>
          </div>
          <p className="small muted">Write it down or take a screenshot. You’ll need it to check progress, rate the fix or reopen it.</p>
          <div className="row wrap" style={{ justifyContent: 'center', marginTop: '1.25rem' }}>
            <Link className="button primary" to={`/track/${result.tracking_id}`}><Search size={18} /> Follow this report</Link>
            <button onClick={() => { setResult(null); setCopied(false) }}><Plus size={18} /> Report another problem</button>
          </div>
        </div>
      </section>
    )
  }

  return (
    <section className="narrow">
      <div className="page-head">
        <div>
          <div className="eyebrow">{steward ? <><UserRoundCheck size={14} /> Steward</> : <><ClipboardPen size={14} /> New report</>}</div>
          <h1>{steward ? 'Report for a resident' : 'Report a problem'}</h1>
          <p>{steward
            ? 'You will be recorded as the submitter, not as the affected resident.'
            : 'Takes about a minute. You don’t need to give your name.'}</p>
        </div>
      </div>
      <form onSubmit={submit} className="card" noValidate>
        <fieldset>
          <legend><span className="step-num">1</span> What is the problem?</legend>
          <div className="choices">
            {cats.map((c) => (
              <label key={c.code} className={`choice ${f.category_code === c.code ? 'selected' : ''}`}>
                <input type="radio" name="category" value={c.code} checked={f.category_code === c.code}
                  onChange={set('category_code')} />
                <CategoryIcon code={c.code} chip small />
                {c.name}
                {f.category_code === c.code && <CheckCircle2 size={18} className="check" aria-hidden="true" />}
              </label>
            ))}
          </div>
        </fieldset>

        <p className="notice gold small" role="note">
          <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
          <span><strong>Danger to life right now?</strong> Nkabom Fix is not an emergency service. Call 112 (Ghana) or your local
            emergency number, then report it here.</span>
        </p>

        <fieldset>
          <legend><span className="step-num">2</span> Where is it?</legend>
          {steward && zones.length > 1 && (
            <label>Zone
              <select value={f.zone_code} onChange={set('zone_code')} required>
                <option value="">Choose zone</option>
                {zones.map((z) => <option key={z.code} value={z.code}>{z.name}</option>)}
              </select>
            </label>
          )}
          <button type="button" className={f.latitude ? '' : 'primary'} onClick={useMyLocation} disabled={locating}
            style={{ width: '100%' }}>
            {locating ? <><span className="spinner" aria-hidden="true" /> Finding you…</>
              : <><LocateFixed size={19} /> {f.latitude ? 'Update my location' : 'Use my current location'}</>}
          </button>
          {f.latitude && (
            <div className="location-box"><MapPin size={20} />
              <span>Location captured<span className="hint" style={{ margin: 0 }}>{f.latitude}, {f.longitude}</span></span>
            </div>
          )}
          <label style={{ marginTop: f.latitude ? 0 : '1rem' }}>
            {f.latitude ? 'Landmark ' : 'Or describe a nearby landmark '}<span className="optional">{f.latitude ? '(optional, helps the team find it)' : ''}</span>
            <input value={f.location_text} onChange={set('location_text')} maxLength={300}
              placeholder="e.g. behind the community clinic, near the blue kiosk" />
          </label>
          {!steward && !f.latitude && zones.length > 1 && (
            <label>Which area is it in? <span className="optional">(helps us send it to the right team)</span>
              <select value={f.zone_code} onChange={set('zone_code')}>
                <option value="">Not sure</option>
                {zones.map((z) => <option key={z.code} value={z.code}>{z.name}</option>)}
              </select>
            </label>
          )}
        </fieldset>

        <fieldset>
          <legend><span className="step-num">3</span> Describe it</legend>
          <label className="sr-only" htmlFor="desc">Description</label>
          <textarea id="desc" value={f.description} onChange={set('description')} required minLength={3} maxLength={2000} rows={3}
            placeholder="What is wrong, and since when? You can write in any language." style={{ marginTop: 0 }} />
          <div style={{ marginTop: '0.75rem' }}>
            {photo ? (
              <div className="photo-preview">
                {preview && <img src={preview} alt="Selected photo" />}
                <span className="small" style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis' }}>{photo.name}</span>
                <button type="button" className="small ghost" onClick={() => setPhoto(null)}><X size={16} /> Remove</button>
              </div>
            ) : (
              <label className="dropzone">
                <span className="icon-chip sm"><Camera size={18} /></span>
                <span>Add a photo <span className="optional">(optional)</span><span className="hint">JPEG, PNG or WebP · helps the team see the problem</span></span>
                <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setPhoto(e.target.files[0] || null)} />
              </label>
            )}
          </div>
        </fieldset>

        <fieldset>
          <legend><span className="step-num">4</span> Get updates <span className="optional">(optional)</span></legend>
          <label>{steward ? 'Resident’s phone number' : 'Your phone number'}
            <input value={f.reporter_contact} onChange={set('reporter_contact')} inputMode="tel" maxLength={200}
              placeholder="Leave empty to stay anonymous" autoComplete="tel" />
            <span className="hint"><Lock size={12} style={{ verticalAlign: '-1px' }} /> Never shown publicly. Only the coordinator can see it.</span>
          </label>
          {f.reporter_contact && (
            <>
              <div style={{ marginBottom: '1rem' }}>
                <div className="small" style={{ fontWeight: 600, color: 'var(--ink-2)', marginBottom: '0.35rem' }}>Send updates by</div>
                <div className="segmented" role="radiogroup" aria-label="Send updates by">
                  {[['whatsapp', 'WhatsApp'], ['sms', 'SMS']].map(([v, l]) => (
                    <button type="button" key={v} role="radio" aria-checked={f.contact_preference === v}
                      className={f.contact_preference === v ? 'on' : ''}
                      onClick={() => setF({ ...f, contact_preference: v })}>{l}</button>
                  ))}
                </div>
              </div>
              {steward ? (
                <label>Resident consent to be contacted
                  <select value={f.consent_recorded} onChange={set('consent_recorded')}>
                    <option value="not_recorded">Not recorded</option>
                    <option value="given">Given</option>
                    <option value="declined">Declined</option>
                  </select>
                </label>
              ) : (
                <label className="inline">
                  <input type="checkbox" checked={f.consent} onChange={set('consent')} />
                  I agree to receive updates about this report.
                </label>
              )}
            </>
          )}
        </fieldset>

        {error && <p className="error" role="alert">{error}</p>}
        <button type="submit" className="primary big" disabled={busy}>
          {busy ? <><span className="spinner" aria-hidden="true" /> Sending…</> : <><Send size={19} /> Send report</>}
        </button>
      </form>
    </section>
  )
}
