import { Suspense, lazy, useEffect, useState } from 'react'
import { NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import {
  BarChart3, Briefcase, ClipboardPen, Globe2, HandCoins, Home as HomeIcon, ListChecks, LogOut, Menu, MessageCircle,
  MessagesSquare, Search, Settings, ShieldCheck, UserRound, Users, X,
} from 'lucide-react'
import { useAuth } from './auth.jsx'
import Logo from './components/Logo.jsx'
import OutboxBanner from './components/OutboxBanner.jsx'
import { Loading, initials } from './components/ui.jsx'
import Chat from './pages/Chat.jsx'
import Home from './pages/Home.jsx'
import Login from './pages/Login.jsx'
import Privacy from './pages/Privacy.jsx'
import PublicIssues from './pages/PublicIssues.jsx'
import ReportForm from './pages/ReportForm.jsx'
import FindFixers from './pages/hire/FindFixers.jsx'
import FixerJoin from './pages/hire/FixerJoin.jsx'
import FixerPublic from './pages/hire/FixerPublic.jsx'
import HireJob from './pages/hire/HireJob.jsx'
import HirePost from './pages/hire/HirePost.jsx'
import Track from './pages/Track.jsx'
import TranslateMenu from './TranslateMenu.jsx'

// Staff and fixer screens load only when opened, so residents on mobile data download less (week 7: low bandwidth).
const Admin = lazy(() => import('./pages/admin/Admin.jsx'))
const Dashboard = lazy(() => import('./pages/Dashboard.jsx'))
const Outbox = lazy(() => import('./pages/Outbox.jsx'))
const Queue = lazy(() => import('./pages/Queue.jsx'))
const FixerJob = lazy(() => import('./pages/hire/FixerJob.jsx'))
const FixerJobs = lazy(() => import('./pages/hire/FixerJobs.jsx'))
const FixerProfile = lazy(() => import('./pages/hire/FixerProfile.jsx'))
const HireAdmin = lazy(() => import('./pages/hire/HireAdmin.jsx'))
const TicketDetail = lazy(() => import('./pages/TicketDetail.jsx'))

const ROLE_NAMES = {
  admin: 'Administrator', coordinator: 'Coordinator', steward: 'Steward', responder: 'Fixer',
  verifier: 'Verifier', oversight: 'Oversight', fixer: 'Independent fixer',
}

const homeFor = (user) => (user?.role === 'fixer' ? '/fixer/jobs' : '/staff/queue')

function Protected({ roles, fixer = false, children }) {
  const { user, loading, hasRole } = useAuth()
  if (loading) return <Loading />
  if (!user) return <Navigate to="/login" replace />
  // Fixer accounts only have the paid-jobs area; staff pages are not theirs (and vice versa).
  if (fixer !== (user.role === 'fixer')) return <Navigate to={homeFor(user)} replace />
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
  ['/hire', 'Hire a fixer', HandCoins],
  ['/public', 'Neighbourhood status', Globe2],
  ['/fixers', 'Find a fixer', Users],  // menu only: the top bar shows items 1-3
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
            {PUBLIC_LINKS.slice(1, 4).map(([to, label]) => <NavLink key={to} to={to}>{label}</NavLink>)}
            <TranslateMenu />
            <NavLink to={user ? homeFor(user) : '/login'}>{user ? (user.role === 'fixer' ? 'My jobs' : 'Staff workspace') : 'Sign in'}</NavLink>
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
            <NavLink to={user ? homeFor(user) : '/login'}><ShieldCheck size={19} />{user ? (user.role === 'fixer' ? 'My jobs' : 'Staff workspace') : 'Sign in'}</NavLink>
            <div style={{ padding: '0.5rem 0.75rem' }}><TranslateMenu /></div>
          </nav>
        )}
      </header>
      <main id="main"><OutboxBanner />{children}</main>
      <footer className="site-footer">
        <div className="inner">
          <Logo size={28} tagline={false} />
          <nav aria-label="Footer">
            <NavLink to="/report">Report</NavLink>
            <NavLink to="/track">Track</NavLink>
            <NavLink to="/hire">Hire a fixer</NavLink>
            <NavLink to="/fixers" end>Find a fixer</NavLink>
            <NavLink to="/fixers/join">Become a fixer</NavLink>
            <NavLink to="/public">Status</NavLink>
            <NavLink to="/login">Sign in</NavLink>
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
  const { user, hasRole } = useAuth()
  if (user?.role === 'fixer') {
    return (
      <nav className="side-nav" aria-label="Fixer">
        <div className="side-label">Paid jobs</div>
        <NavLink to="/fixer/jobs" end><Briefcase size={19} />Jobs</NavLink>
        <NavLink to="/fixer/profile"><UserRound size={19} />My profile</NavLink>
        <div className="side-label">Public site</div>
        <NavLink to="/" end><HomeIcon size={19} />Home</NavLink>
      </nav>
    )
  }
  const links = [
    hasRole('coordinator', 'responder', 'verifier', 'oversight', 'steward') && ['/staff/queue', 'Tickets', ListChecks],
    hasRole('steward', 'coordinator') && ['/staff/steward', 'Report for a resident', ClipboardPen],
    hasRole('coordinator', 'oversight') && ['/staff/dashboard', 'Dashboard', BarChart3],
    hasRole('coordinator') && ['/staff/hire', 'Fixers & paid jobs', HandCoins],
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
  const { user } = useAuth()
  const [open, setOpen] = useState(false)
  useCloseOnNavigate(setOpen)
  return (
    <div className="staff-shell">
      <a href="#main" className="skip-link">Skip to content</a>
      <aside className="sidebar">
        <NavLink to={homeFor(user)} style={{ textDecoration: 'none' }}><Logo light /></NavLink>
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
        <main id="main"><OutboxBanner />{children}</main>
      </div>
    </div>
  )
}

// A title per page, so people (and screen readers) know where they are (WCAG 2.4.2, Nielsen #1).
const TITLES = [
  [/^\/$/, 'Report and track neighbourhood repairs'],
  [/^\/report/, 'Report a problem'],
  [/^\/track/, 'Track a report'],
  [/^\/public/, 'Neighbourhood status'],
  [/^\/chat/, 'WhatsApp demo'],
  [/^\/privacy/, 'Privacy policy'],
  [/^\/login/, 'Sign in'],
  [/^\/hire\/job/, 'Your job'],
  [/^\/hire/, 'Hire a fixer'],
  [/^\/fixers\/join/, 'Become a fixer'],
  [/^\/fixers\/\d+/, 'Fixer profile'],
  [/^\/fixers/, 'Find a fixer'],
  [/^\/fixer\/jobs\/\d+/, 'Job'],
  [/^\/fixer\/jobs/, 'My jobs'],
  [/^\/fixer\/profile/, 'My profile'],
  [/^\/staff\/hire/, 'Fixers and paid jobs'],
  [/^\/staff\/steward/, 'Report for a resident'],
  [/^\/staff\/queue/, 'Tickets'],
  [/^\/staff\/tickets/, 'Ticket'],
  [/^\/staff\/dashboard/, 'Dashboard'],
  [/^\/staff\/admin/, 'Settings'],
  [/^\/staff\/outbox/, 'Messages'],
]

function usePageTitle(pathname) {
  useEffect(() => {
    const match = TITLES.find(([re]) => re.test(pathname))
    document.title = `${match ? match[1] : 'Page not found'} · Nkabom Fix`
  }, [pathname])
}

export default function App() {
  const { pathname } = useLocation()
  usePageTitle(pathname)
  const staff = pathname.startsWith('/staff') || pathname.startsWith('/fixer/')
  const Shell = staff ? StaffShell : PublicShell
  return (
    <Shell>
      <Suspense fallback={<Loading />}>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/report" element={<ReportForm mode="resident" />} />
        <Route path="/track" element={<Track />} />
        <Route path="/track/:trackingId" element={<Track />} />
        <Route path="/public" element={<PublicIssues />} />
        <Route path="/chat" element={<Chat />} />
        <Route path="/privacy" element={<Privacy />} />
        <Route path="/login" element={<Login />} />
        <Route path="/hire" element={<HirePost />} />
        <Route path="/hire/job/:code" element={<HireJob />} />
        <Route path="/fixers/join" element={<FixerJoin />} />
        <Route path="/fixers" element={<FindFixers />} />
        <Route path="/fixers/:id" element={<FixerPublic />} />
        <Route path="/fixer/jobs" element={<Protected fixer><FixerJobs /></Protected>} />
        <Route path="/fixer/jobs/:id" element={<Protected fixer><FixerJob /></Protected>} />
        <Route path="/fixer/profile" element={<Protected fixer><FixerProfile /></Protected>} />
        <Route path="/staff/hire" element={<Protected roles={['coordinator']}><HireAdmin /></Protected>} />
        <Route path="/staff" element={<Navigate to="/staff/queue" replace />} />
        <Route path="/staff/steward" element={<Protected roles={['steward', 'coordinator']}><ReportForm mode="steward" /></Protected>} />
        <Route path="/staff/queue" element={<Protected><Queue /></Protected>} />
        <Route path="/staff/tickets/:id" element={<Protected><TicketDetail /></Protected>} />
        <Route path="/staff/dashboard" element={<Protected roles={['coordinator', 'oversight']}><Dashboard /></Protected>} />
        <Route path="/staff/admin" element={<Protected roles={['coordinator']}><Admin /></Protected>} />
        <Route path="/staff/outbox" element={<Protected roles={['coordinator']}><Outbox /></Protected>} />
        <Route path="*" element={<div className="card narrow empty"><h1>Page not found</h1><p>That page doesn’t exist.</p></div>} />
      </Routes>
      </Suspense>
    </Shell>
  )
}
