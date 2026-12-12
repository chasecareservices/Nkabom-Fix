import { Link } from 'react-router-dom'

export default function Home() {
  return (
    <section className="narrow">
      <div className="card hero">
        <h1>Report a neighborhood problem</h1>
        <p>Broken pipes, overflowing waste, blocked drains, dead streetlights, or a clinic or school that needs repair.
          Every report gets a tracking ID, an owner, and a deadline — and you are told when it is fixed.</p>
        <Link className="button primary big" to="/report">Report a problem</Link>
      </div>
      <div className="grid2">
        <Link className="card tile" to="/track"><h2>Check a report</h2><p>Enter your tracking ID.</p></Link>
        <Link className="card tile" to="/public"><h2>Neighborhood status</h2><p>See what has been reported and fixed.</p></Link>
        <Link className="card tile" to="/chat"><h2>Message demo</h2><p>Try the WhatsApp / SMS style flow.</p></Link>
        <Link className="card tile" to="/login"><h2>Staff &amp; stewards</h2><p>Sign in to triage and update tickets.</p></Link>
      </div>
    </section>
  )
}
