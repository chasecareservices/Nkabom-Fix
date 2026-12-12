import { NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth.jsx'
import Admin from './pages/admin/Admin.jsx'
import Chat from './pages/Chat.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Home from './pages/Home.jsx'
import Login from './pages/Login.jsx'
import Outbox from './pages/Outbox.jsx'
import PublicIssues from './pages/PublicIssues.jsx'
import Queue from './pages/Queue.jsx'
import ReportForm from './pages/ReportForm.jsx'
import TicketDetail from './pages/TicketDetail.jsx'
import Track from './pages/Track.jsx'
import TranslateMenu from './TranslateMenu.jsx'

function Protected({ roles, children }) {
  const { user, loading, hasRole } = useAuth()
  if (loading) return <p className="muted">Loading…</p>
  if (!user) return <Navigate to="/login" replace />
  if (roles && !hasRole(...roles)) return <p className="error">Your role cannot open this page.</p>
  return children
}

export default function App() {
  const { user, logout, hasRole } = useAuth()
  return (
    <>
      <header className="topbar">
        <NavLink to="/" className="brand">Nkabom Fix</NavLink>
        <nav>
          <NavLink to="/report">Report</NavLink>
          <NavLink to="/track">Track</NavLink>
          <NavLink to="/public">Public status</NavLink>
          <NavLink to="/chat">Message demo</NavLink>
          {user && hasRole('coordinator', 'responder', 'verifier', 'oversight', 'steward') && (
            <NavLink to="/staff/queue">Tickets</NavLink>
          )}
          {user && hasRole('steward', 'coordinator') && <NavLink to="/staff/steward">Steward form</NavLink>}
          {user && hasRole('coordinator', 'oversight') && <NavLink to="/staff/dashboard">Dashboard</NavLink>}
          {user && hasRole('coordinator') && <NavLink to="/staff/outbox">Messages</NavLink>}
          {user && hasRole('coordinator') && <NavLink to="/staff/admin">Settings</NavLink>}
          <TranslateMenu />
          {user ? (
            <button className="link" onClick={logout}>Sign out ({user.name})</button>
          ) : (
            <NavLink to="/login">Staff sign in</NavLink>
          )}
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/report" element={<ReportForm mode="resident" />} />
          <Route path="/track" element={<Track />} />
          <Route path="/track/:trackingId" element={<Track />} />
          <Route path="/public" element={<PublicIssues />} />
          <Route path="/chat" element={<Chat />} />
          <Route path="/login" element={<Login />} />
          <Route path="/staff/steward" element={<Protected roles={['steward', 'coordinator']}><ReportForm mode="steward" /></Protected>} />
          <Route path="/staff/queue" element={<Protected><Queue /></Protected>} />
          <Route path="/staff/tickets/:id" element={<Protected><TicketDetail /></Protected>} />
          <Route path="/staff/dashboard" element={<Protected roles={['coordinator', 'oversight']}><Dashboard /></Protected>} />
          <Route path="/staff/admin" element={<Protected roles={['coordinator']}><Admin /></Protected>} />
          <Route path="/staff/outbox" element={<Protected roles={['coordinator']}><Outbox /></Protected>} />
          <Route path="*" element={<p>Page not found.</p>} />
        </Routes>
      </main>
    </>
  )
}
