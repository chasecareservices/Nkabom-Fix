import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, submitReport } from '../api.js'

const EMPTY = {
  category_code: '',
  description: '',
  location_text: '',
  latitude: '',
  longitude: '',
  reporter_contact: '',
  contact_preference: 'sms',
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
  const [locating, setLocating] = useState(false)

  useEffect(() => {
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
    else data.consent_given = Boolean(f.reporter_contact) && f.consent
    setBusy(true)
    try {
      setResult(await submitReport(steward ? '/steward/reports' : '/reports', data, photo))
      setF({ ...EMPTY, zone_code: f.zone_code })
      setPhoto(null)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  if (result) {
    return (
      <section className="card narrow">
        <h1>{result.attached_to_existing ? 'Already reported — thank you' : 'Report received'}</h1>
        <p>{result.message}</p>
        <p className="tracking" translate="no">{result.tracking_id}</p>
        <p className="muted">Write this ID down. You can check progress at any time.</p>
        <div className="row">
          <Link className="button" to={`/track/${result.tracking_id}`}>Check status</Link>
          <button className="secondary" onClick={() => setResult(null)}>Report another problem</button>
        </div>
      </section>
    )
  }

  return (
    <section className="card narrow">
      <h1>{steward ? 'Steward report (on behalf of a resident)' : 'Report a problem'}</h1>
      {steward && <p className="muted">You will be recorded as the submitter, not as the affected resident.</p>}
      <form onSubmit={submit}>
        <fieldset>
          <legend>1. What is the problem?</legend>
          <div className="choices">
            {cats.map((c) => (
              <label key={c.code} className={`choice ${f.category_code === c.code ? 'selected' : ''}`}>
                <input type="radio" name="category" value={c.code} checked={f.category_code === c.code}
                  onChange={set('category_code')} />
                {c.name}
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset>
          <legend>2. Where is it?</legend>
          {steward && zones.length > 1 && (
            <label>Zone
              <select value={f.zone_code} onChange={set('zone_code')} required>
                <option value="">Choose zone</option>
                {zones.map((z) => <option key={z.code} value={z.code}>{z.name}</option>)}
              </select>
            </label>
          )}
          <button type="button" className="secondary" onClick={useMyLocation} disabled={locating}>
            {locating ? 'Getting location…' : f.latitude ? 'Location captured ✓ (tap to refresh)' : 'Use my current location'}
          </button>
          {f.latitude && <p className="muted small">{f.latitude}, {f.longitude}</p>}
          <label>Nearby landmark or directions
            <input value={f.location_text} onChange={set('location_text')} maxLength={300}
              placeholder="e.g. behind the community clinic, near the blue kiosk" />
          </label>
        </fieldset>

        <fieldset>
          <legend>3. Describe it</legend>
          <textarea value={f.description} onChange={set('description')} required minLength={3} maxLength={2000} rows={3}
            placeholder="What is wrong, and since when?" />
          <label>Photo (optional)
            <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setPhoto(e.target.files[0] || null)} />
          </label>
        </fieldset>

        <fieldset>
          <legend>4. Updates (optional)</legend>
          <label>{steward ? "Resident's phone number" : 'Your phone number'}
            <input value={f.reporter_contact} onChange={set('reporter_contact')} inputMode="tel" maxLength={200}
              placeholder="Leave empty to stay anonymous" />
          </label>
          {f.reporter_contact && (
            <>
              <label>Send updates by
                <select value={f.contact_preference} onChange={set('contact_preference')}>
                  <option value="sms">SMS</option>
                  <option value="whatsapp">WhatsApp</option>
                </select>
              </label>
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
                  I agree to receive updates about this report. My number will not be shown publicly.
                </label>
              )}
            </>
          )}
        </fieldset>

        {error && <p className="error" role="alert">{error}</p>}
        <button type="submit" className="primary big" disabled={busy}>{busy ? 'Sending…' : 'Send report'}</button>
      </form>
    </section>
  )
}
