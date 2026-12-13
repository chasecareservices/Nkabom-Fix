import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { BarChart3, ListChecks, LogIn, ShieldCheck, Wrench } from 'lucide-react'
import Logo from '../components/Logo.jsx'
import { useAuth } from '../auth.jsx'
import { ROLE_HOME } from '../labels.js'

export default function Login() {
  const { login } = useAuth()
  const nav = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const user = await login(username, password)
      nav(ROLE_HOME[user.role] || '/staff/queue')
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="auth">
      <div className="auth-panel">
        <div className="hero-pattern" aria-hidden="true" />
        <Logo light />
        <h2 style={{ marginTop: '1.5rem' }}>Staff, partner &amp; fixer workspace</h2>
        <ul>
          <li><ListChecks size={18} /> Coordinators triage reports and assign the right fixer</li>
          <li><Wrench size={18} /> Fixers accept jobs and upload proof when done</li>
          <li><ShieldCheck size={18} /> Verifiers confirm fixes before anything is closed</li>
          <li><BarChart3 size={18} /> Oversight follows deadlines and results</li>
          <li><Wrench size={18} /> Independent fixers find paid jobs nearby</li>
        </ul>
      </div>
      <div className="auth-form">
        <h1>Sign in</h1>
        <p className="muted">Staff: use the email or phone your coordinator registered. Fixers: use your phone number.</p>
        <form onSubmit={submit} style={{ marginTop: '1.5rem' }}>
          <label>Email or phone<input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required autoFocus /></label>
          <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required /></label>
          {error && <p className="error" role="alert">{error}</p>}
          <button className="primary big" disabled={busy}>
            {busy ? <><span className="spinner" aria-hidden="true" /> Signing in…</> : <><LogIn size={19} /> Sign in</>}
          </button>
        </form>
        <p className="small muted" style={{ marginTop: '1.25rem' }}>Residents don’t need an account. <Link to="/report">Report a problem</Link> or <Link to="/track">track a report</Link>.
          {' '}Tradesperson? <Link to="/fixers/join">Join as a fixer</Link>.</p>
        {import.meta.env.DEV && (
          <p className="notice gold small" style={{ marginTop: '1rem' }}>Demo accounts (development only): coordinator@pilot.local,
            steward@pilot.local, water@pilot.local, verifier@pilot.local, oversight@pilot.local, admin@pilot.local, password pilot123.</p>
        )}
      </div>
    </section>
  )
}
