import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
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
    <section className="card narrow">
      <h1>Staff sign in</h1>
      <form onSubmit={submit}>
        <label>Email or phone<input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required /></label>
        <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required /></label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
      {import.meta.env.DEV && (
        <p className="muted small">Demo accounts: coordinator@pilot.local, steward@pilot.local, water@pilot.local,
          works@pilot.local, waste@pilot.local, team@pilot.local, verifier@pilot.local, oversight@pilot.local —
          password <code>pilot123</code>.</p>
      )}
    </section>
  )
}
