import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight, BadgeCheck, ClipboardPen, Globe2, HandCoins, MessageCircle, Search, Smartphone, UserPlus, UserRoundCheck, Wrench,
} from 'lucide-react'
import { api } from '../api.js'
import { CategoryIcon } from '../components/ui.jsx'
import Slideshow from '../components/Slideshow.jsx'

const CHANNELS = [
  [Smartphone, '', 'On the web', 'A short form on any phone: choose the problem, share your location, add a photo.', '/report', 'Open the form'],
  [MessageCircle, 'gold', 'On WhatsApp', 'Say hi to our number and answer a simple menu, in your own language.', '/chat', 'Try the demo'],
  [UserRoundCheck, 'clay', 'Through a steward', 'Tell a trusted local steward. They submit it for you and keep you posted.', null, null],
]

const SLIDES = [
  { src: '/images/pipe-before-after.webp', width: 1000, height: 563, title: 'Reported, repaired, checked',
    text: 'A cracked pipe, before and after the fix.', to: '/report', cta: 'Report a problem',
    alt: 'Before and after: a cracked water pipe, then the same pipe sealed and repaired.' },
  { src: '/images/plumber-and-electrician.webp', width: 960, height: 640, title: 'Hire a checked fixer',
    text: 'Plumbers, electricians and more. Compare prices first.', to: '/hire', cta: 'Get prices',
    alt: 'A plumber fixing pipes under a sink, and an electrician in a hard hat working on a meter box.' },
  { src: '/images/plumber.webp', width: 626, height: 417, title: 'Real tradespeople near you',
    text: 'See their photos, past work and reviews.', to: '/fixers', cta: 'Find a fixer',
    alt: 'A plumber kneeling under a sink with a wrench.' },
  { src: '/images/fixer-handshake.webp', width: 626, height: 417, title: 'Pay when you are happy',
    text: 'You confirm the job is done before it is closed.', to: '/hire', cta: 'How it works',
    alt: 'A smiling tradeswoman in a hard hat and safety vest shaking hands with a customer.' },
  { src: '/images/broken-pipe.webp', width: 960, height: 540, title: 'See a problem? Report it',
    text: 'Burst pipes, waste, drains and streetlights across Ghana and Africa.', to: '/report', cta: 'Report now',
    alt: 'A broken water pipe lying in the dirt beside a newer white pipe.' },
]

const STEPS = [
  ['You report', 'You get a tracking number like NKF-ABCD2345 straight away.'],
  ['Someone owns it', 'A coordinator sends it to the right team, with a deadline.'],
  ['It gets fixed', 'Late jobs are chased automatically, up the chain if needed.'],
  ['It’s checked', 'A different person confirms the fix before it is closed. You can rate it.'],
]

function LiveStats() {
  const [s, setS] = useState(null)
  useEffect(() => { api('/public/summary').then(setS).catch(() => {}) }, [])
  if (!s) return null
  const items = [
    [s.reports_received, 'reports this week'],
    [s.issues_fixed, 'fixed and verified'],
    [s.open_issues, 'being worked on'],
    [s.median_days_to_fix != null ? `${s.median_days_to_fix} d` : '—', 'median time to fix'],
  ]
  return (
    <section className="section" aria-labelledby="live-title">
      <div className="row space" style={{ alignItems: 'baseline' }}>
        <h2 id="live-title" style={{ margin: 0 }}>This week in the neighbourhood</h2>
        <Link to="/public" className="small">See all issues <ArrowRight size={14} style={{ verticalAlign: '-2px' }} /></Link>
      </div>
      <div className="stat-strip">
        {items.map(([v, l]) => <div key={l}><strong>{v}</strong><span>{l}</span></div>)}
      </div>
    </section>
  )
}

export default function Home() {
  return (
    <>
      <section className="hero">
        <div className="hero-pattern" aria-hidden="true" />
        <div className="hero-grid" style={{ position: 'relative' }}>
          <div>
            <div className="eyebrow"><Wrench size={14} /> Nkabom means unity</div>
            <h1>See a problem? <em>Report it.</em> We’ll see it fixed.</h1>
            <p className="lead">Broken pipes, overflowing waste, blocked drains, dark streetlights, a clinic or school
              needing repair. Every report gets an owner, a deadline and a check that it’s really fixed.</p>
            <div className="hero-actions">
              <Link className="button gold" to="/report"><ClipboardPen size={19} /> Report a problem</Link>
              <Link className="button ghost-light" to="/track"><Search size={19} /> Track a report</Link>
            </div>
          </div>
          <div className="hero-art">
            <Slideshow slides={SLIDES} label="Nkabom Fix in pictures" />
          </div>
        </div>
      </section>

      <section className="section" aria-labelledby="ways-title">
        <div className="section-head">
          <h2 id="ways-title">Three ways to report. No app needed.</h2>
          <p>Use whatever is easiest for you. Your phone number is never shown publicly.</p>
        </div>
        <div className="grid3">
          {CHANNELS.map(([Icon, tone, title, text, to, cta]) => (
            <div className="card channel" key={title} style={{ margin: 0 }}>
              <span className={`icon-chip ${tone}`}><Icon size={22} /></span>
              <h3>{title}</h3>
              <p>{text}</p>
              {to && <p style={{ marginTop: '0.75rem' }}><Link to={to} className="small"><strong>{cta}</strong> <ArrowRight size={14} style={{ verticalAlign: '-2px' }} /></Link></p>}
            </div>
          ))}
        </div>
      </section>

      <section className="section" aria-labelledby="how-title">
        <div className="section-head">
          <h2 id="how-title">How a report becomes a fix</h2>
          <p>Nothing gets lost: every step is tracked, and you hear back at each one.</p>
        </div>
        <ol className="steps" style={{ padding: 0 }}>
          {STEPS.map(([title, text], i) => (
            <li key={title}><span className="n">STEP {i + 1}</span><h3>{title}</h3><p>{text}</p></li>
          ))}
        </ol>
        <figure className="photo-figure">
          <img src="/images/pipe-before-after.webp" width="1000" height="563" loading="lazy" decoding="async"
            alt="Before and after: a cracked water pipe, then the same pipe sealed and repaired." />
          <figcaption>Before and after: a cracked pipe, reported and repaired.</figcaption>
        </figure>
      </section>

      <section className="section" aria-labelledby="what-title">
        <div className="section-head">
          <h2 id="what-title">What you can report</h2>
        </div>
        <img className="photo-banner" src="/images/broken-pipe.webp" width="960" height="540" loading="lazy" decoding="async"
          alt="A broken water pipe lying in the dirt beside a newer white pipe." />
        <div className="grid3" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))' }}>
          {[['water_leak', 'Water leaks & burst pipes'], ['solid_waste', 'Overflowing waste'], ['drainage', 'Blocked drains'],
            ['streetlight', 'Streetlights out'], ['facility', 'Clinic & school repairs']].map(([code, label]) => (
            <Link key={code} to="/report" className="card tile row" style={{ margin: 0, gap: '0.75rem' }}>
              <CategoryIcon code={code} chip /> <strong>{label}</strong>
            </Link>
          ))}
        </div>
      </section>

      <LiveStats />

      <section className="hire-band" aria-label="Hire a fixer">
        <div className="card">
          <img className="card-photo" src="/images/plumber.webp" width="626" height="417" loading="lazy" decoding="async"
            alt="A plumber kneeling under a sink with a wrench." />
          <span className="icon-chip gold"><HandCoins size={20} /></span>
          <h3>Need a job done at home?</h3>
          <p>Leaking tap, faulty socket, broken door? Post it, compare prices from approved local fixers, and pay when you’re happy.</p>
          <Link to="/hire" className="button primary">Hire a fixer <ArrowRight size={17} /></Link>
        </div>
        <div className="card">
          <img className="card-photo" src="/images/fixer-handshake.webp" width="626" height="417" loading="lazy" decoding="async"
            alt="A smiling tradeswoman in a hard hat and safety vest shaking hands with a customer." />
          <span className="icon-chip clay"><UserPlus size={20} /></span>
          <h3>Plumber, electrician, mason or carpenter?</h3>
          <p>Join as a fixer. Get paid jobs from your neighbourhood on WhatsApp and build your name with good ratings.</p>
          <Link to="/fixers/join" className="button">Earn as a fixer <ArrowRight size={17} /></Link>
        </div>
      </section>

      <section className="cta-band">
        <div>
          <h2><BadgeCheck size={22} style={{ verticalAlign: '-4px', color: 'var(--gold-600)' }} /> Already reported something?</h2>
          <p>Enter your tracking number to see who is working on it and when it’s due.</p>
        </div>
        <div className="row wrap" style={{ margin: 0 }}>
          <Link className="button primary" to="/track"><Search size={18} /> Track a report</Link>
          <Link className="button" to="/public"><Globe2 size={18} /> Neighbourhood status</Link>
        </div>
      </section>
    </>
  )
}
