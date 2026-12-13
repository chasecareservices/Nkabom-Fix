import { useEffect, useState } from 'react'
import { NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import {
  BarChart3, ClipboardPen, Globe2, Home as HomeIcon, ListChecks, LogOut, Menu, MessageCircle, MessagesSquare,
  Search, Settings, ShieldCheck, X,
} from 'lucide-react'
import { useAuth } from './auth.jsx'
import Logo from './components/Logo.jsx'
import { Loading, initials } from './components/ui.jsx'
import Admin from './pages/admin/Admin.jsx'
import Chat from './pages/Chat.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Home from './pages/Home.jsx'
import Login from './pages/Login.jsx'
import Outbox from './pages/Outbox.jsx'
import Privacy from './pages/Privacy.jsx'
import PublicIssues from './pages/PublicIssues.jsx'
import Queue from './pages/Queue.jsx'
import ReportForm from './pages/ReportForm.jsx'
import TicketDetail from './pages/TicketDetail.jsx'
import Track from './pages/Track.jsx'
import TranslateMenu from './TranslateMenu.jsx'

const ROLE_NAMES = {
  admin: 'Administrator', coordinator: 'Coordinator', steward: 'Steward', responder: 'Fixer',
  verifier: 'Verifier', oversight: 'Oversight',
}

function Protected({ roles, children }) {
  const { user, loading, hasRole } = useAuth()
  if (loading) return <Loading />
  if (!user) return <Navigate to="/login" replace />
  if (roles && !hasRole(...roles)) return <p className="error">Your role cannot open this page.</p>
  return children
}

/** Close mobile menus whenever the page changes. */
function useCloseOnNavigate(setOpen) {
  const { pathname, search } = useLocation()
  useEffect(() => { setOpen(false) }, [pathname, search, setOpen])
}

const PUBLIC_LINKS = [
  ['/report', 'Report a problem', ClipboardPen],
  ['/track', 'Track a report', Search],
  ['/public', 'Neighbourhood status', Globe2],
  ['/chat', 'WhatsApp demo', MessageCircle],
]

function PublicShell({ children }) {
  const { user } = useAuth()
  const [open, setOpen] = useState(false)
  useCloseOnNavigate(setOpen)
  return (
    <>
      <a href="#main" className="skip-link">Skip to content</a>
      <div className="kente" aria-hidden="true" />
      <header className="site-header">
        <div className="inner">
          <NavLink to="/" aria-label="Nkabom Fix home" style={{ textDecoration: 'none' }}><Logo /></NavLink>
          <nav className="site-nav" aria-label="Main">
            {PUBLIC_LINKS.slice(1).map(([to, label]) => <NavLink key={to} to={to}>{label}</NavLink>)}
            <TranslateMenu />
            <NavLink to={user ? '/staff/queue' : '/login'}>{user ? 'Staff workspace' : 'Staff sign in'}</NavLink>
            <NavLink to="/report" className="button primary small">Report a problem</NavLink>
          </nav>
          <button className="menu-toggle ghost icon" aria-expanded={open} aria-controls="mobile-nav"
            aria-label={open ? 'Close menu' : 'Open menu'} onClick={() => setOpen(!open)}>
            {open ? <X size={22} /> : <Menu size={22} />}
          </button>
        </div>
        {open && (
          <nav id="mobile-nav" className="mobile-nav" aria-label="Main">
            <NavLink to="/" end><HomeIcon size={19} />Home</NavLink>
            {PUBLIC_LINKS.map(([to, label, Icon]) => <NavLink key={to} to={to}><Icon size={19} />{label}</NavLink>)}
            <NavLink to={user ? '/staff/queue' : '/login'}><ShieldCheck size={19} />{user ? 'Staff workspace' : 'Staff sign in'}</NavLink>
            <div style={{ padding: '0.5rem 0.75rem' }}><TranslateMenu /></div>
          </nav>
        )}
      </header>
      <main id="main">{children}</main>
      <footer className="site-footer">
        <div className="inner">
          <Logo size={28} tagline={false} />
          <nav aria-label="Footer">
            <NavLink to="/report">Report</NavLink>
            <NavLink to="/track">Track</NavLink>
            <NavLink to="/public">Status</NavLink>
            <NavLink to="/privacy">Privacy</NavLink>
            <NavLink to="/login">Staff</NavLink>
          </nav>
          <span>No app needed · Web, WhatsApp or a local steward</span>
        </div>
      </footer>
    </>
  )
}

function StaffNav() {
  const { hasRole } = useAuth()
  const links = [
    hasRole('coordinator', 'responder', 'verifier', 'oversight', 'steward') && ['/staff/queue', 'Tickets', ListChecks],
    hasRole('steward', 'coordinator') && ['/staff/steward', 'Report for a resident', ClipboardPen],
    hasRole('coordinator', 'oversight') && ['/staff/dashboard', 'Dashboard', BarChart3],
    hasRole('coordinator') && ['/staff/outbox', 'Messages', MessagesSquare],
    hasRole('coordinator') && ['/staff/admin', 'Settings', Settings],
  ].filter(Boolean)
  return (
    <nav className="side-nav" aria-label="Staff">
      <div className="side-label">Workspace</div>
      {links.map(([to, label, Icon]) => <NavLink key={to} to={to}><Icon size={19} />{label}</NavLink>)}
      <div className="side-label">Public site</div>
      <NavLink to="/" end><HomeIcon size={19} />Home</NavLink>
      <NavLink to="/public"><Globe2 size={19} />Neighbourhood status</NavLink>
    </nav>
  )
}

function UserCard() {
  const { user, logout } = useAuth()
  if (!user) return null
  return (
    <div className="user-card">
      <span className="avatar" aria-hidden="true">{initials(user.name)}</span>
      <span className="who"><strong>{user.name}</strong><span>{ROLE_NAMES[user.role] || user.role}</span></span>
      <button onClick={logout} title="Sign out" aria-label="Sign out"><LogOut size={18} /></button>
    </div>
  )
}

function StaffShell({ children }) {
  const [open, setOpen] = useState(false)
  useCloseOnNavigate(setOpen)
  return (
    <div className="staff-shell">
      <a href="#main" className="skip-link">Skip to content</a>
      <aside className="sidebar">
        <NavLink to="/staff/queue" style={{ textDecoration: 'none' }}><Logo light /></NavLink>
        <StaffNav />
        <UserCard />
      </aside>
      <div className="staff-main">
        <header className="staff-topbar">
          <Logo light size={30} tagline={false} />
          <button className="icon small" aria-expanded={open} aria-label={open ? 'Close menu' : 'Open menu'}
            onClick={() => setOpen(!open)}>{open ? <X size={20} /> : <Menu size={20} />}</button>
        </header>
        {open && <div className="staff-drawer"><StaffNav /><UserCard /></div>}
        <main id="main">{children}</main>
      </div>
    </div>
  )
}

export default function App() {
  const { pathname } = useLocation()
  const staff = pathname.startsWith('/staff')
  const Shell = staff ? StaffShell : PublicShell
  return (
    <Shell>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/report" element={<ReportForm mode="resident" />} />
        <Route path="/track" element={<Track />} />
        <Route path="/track/:trackingId" element={<Track />} />
        <Route path="/public" element={<PublicIssues />} />
        <Route path="/chat" element={<Chat />} />
        <Route path="/privacy" element={<Privacy />} />
        <Route path="/login" element={<Login />} />
        <Route path="/staff" element={<Navigate to="/staff/queue" replace />} />
        <Route path="/staff/steward" element={<Protected roles={['steward', 'coordinator']}><ReportForm mode="steward" /></Protected>} />
        <Route path="/staff/queue" element={<Protected><Queue /></Protected>} />
        <Route path="/staff/tickets/:id" element={<Protected><TicketDetail /></Protected>} />
        <Route path="/staff/dashboard" element={<Protected roles={['coordinator', 'oversight']}><Dashboard /></Protected>} />
        <Route path="/staff/admin" element={<Protected roles={['coordinator']}><Admin /></Protected>} />
        <Route path="/staff/outbox" element={<Protected roles={['coordinator']}><Outbox /></Protected>} />
        <Route path="*" element={<div className="card narrow empty"><h1>Page not found</h1><p>That page doesn’t exist.</p></div>} />
      </Routes>
    </Shell>
  )
}
