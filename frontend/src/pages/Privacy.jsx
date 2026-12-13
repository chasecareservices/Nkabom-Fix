import { ShieldCheck } from 'lucide-react'
import { PageHead } from '../components/ui.jsx'

// Set these in the hosting settings (Vercel → Environment Variables) so the page names who runs the service.
const OPERATOR = import.meta.env.VITE_OPERATOR_NAME || 'The Nkabom Fix pilot team'
const CONTACT = import.meta.env.VITE_PRIVACY_CONTACT || ''
const UPDATED = '13 December 2026'

const SECTIONS = [
  ['Who we are', [
    `${OPERATOR} runs Nkabom Fix, a free service that lets residents report neighbourhood problems such as water leaks, waste, blocked drains, broken streetlights and damaged public facilities, and follows each report until it is fixed.`,
  ]],
  ['What we collect', [
    'The problem you report: its type, description, location and any photos you send.',
    'Your phone number, if you report by WhatsApp or give it on the form. We use it only to send updates about your report, and only if you agree.',
    'Your preferred language, so we can reply in it, and your rating of the fix if you choose to give one.',
    'We do not ask for your name, ID number or payment details.',
  ]],
  ['Stored on your own phone', [
    'If you have no signal when you send a report, it is kept in your browser on your phone, with its photo, until it can be sent. It is then removed. Nobody else can see it there.',
    'If you tap “Affects me too” on the status page, your browser keeps a random code so you can only count once per problem. We store only a scrambled version of that code, never your name or number.',
    'Clearing your browser data removes both.',
  ]],
  ['How we use it', [
    'To send your report to the team responsible for fixing it, check that it was fixed, and tell you about progress.',
    'To combine reports of the same problem, so it is fixed once.',
    'To produce anonymous statistics, such as how many problems were fixed and how quickly.',
  ]],
  ['Who can see it', [
    'Your phone number is stored encrypted. Only the pilot coordinator can view it, and every view is recorded.',
    'The repair team sees the problem, its location and photos, not your phone number.',
    'The public status page shows only the type of problem, its rough area (about 100 metres), whether it is fixed, and the date. It never shows names, phone numbers, descriptions or photos.',
    'We do not sell your information or use it for advertising.',
  ]],
  ['Services that handle your messages', [
    'WhatsApp (Meta) delivers messages between you and the service.',
    'If you write in a language other than English, Google Cloud Translation translates your message for the repair team and translates our replies back.',
    'Supabase stores the data and photos, and Vercel hosts the website. These providers may store data outside Ghana.',
  ]],
  ['How long we keep it', [
    'Reports are kept so that problems can be tracked and analysed. Your phone number is deleted when you reply STOP, and we plan to delete numbers automatically after reports are closed.',
  ]],
  ['Your choices', [
    'Reply STOP on WhatsApp at any time: we delete your number from your reports and send no more updates. Your reports stay open and will still be fixed.',
    'You can report without giving a phone number.',
    'You can ask what we hold about you, or ask us to correct or delete it, using the contact below.',
  ]],
  ['Not an emergency service', [
    'For danger to life, such as fire, exposed live wires or flooding, contact the emergency services directly.',
  ]],
]

export default function Privacy() {
  return (
    <div className="narrow">
      <PageHead eyebrow={<><ShieldCheck size={14} /> Privacy</>} title="Privacy policy"
        subtitle={`How Nkabom Fix handles your information. Last updated ${UPDATED}.`} />
      {SECTIONS.map(([title, items]) => (
        <section className="card" key={title}>
          <h2>{title}</h2>
          <ul>{items.map((t) => <li key={t}>{t}</li>)}</ul>
        </section>
      ))}
      <section className="card">
        <h2>Contact</h2>
        <p>
          Questions or requests about your information: {CONTACT
            ? <a href={CONTACT.includes('@') ? `mailto:${CONTACT}` : undefined}>{CONTACT}</a>
            : 'ask your neighbourhood steward or the pilot coordinator.'}
        </p>
      </section>
    </div>
  )
}
