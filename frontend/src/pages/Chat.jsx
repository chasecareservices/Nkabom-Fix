import { useEffect, useRef, useState } from 'react'
import { MessageCircle, SendHorizontal } from 'lucide-react'
import { api } from '../api.js'
import Logo from '../components/Logo.jsx'
import { PageHead } from '../components/ui.jsx'

/** Simulated WhatsApp/SMS conversation against the mock messaging adapter. */
export default function Chat() {
  const [sender, setSender] = useState('+233200000000')
  const [channel, setChannel] = useState('mock_messaging')
  const [messages, setMessages] = useState([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const end = useRef(null)

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const send = async (e) => {
    e?.preventDefault()
    const msg = text.trim()
    if (!msg) return
    setMessages((m) => [...m, { from: 'me', text: msg }])
    setText('')
    setBusy(true)
    try {
      const res = await api('/channels/mock/inbound', { method: 'POST', body: { sender, text: msg, channel } })
      setMessages((m) => [...m, { from: 'bot', text: res.reply }])
    } catch (err) {
      setMessages((m) => [...m, { from: 'bot', text: `⚠ ${err.message}` }])
    } finally {
      setBusy(false)
    }
  }

  const quick = messages.length ? [] : ['hi', 'STATUS NKF-', 'LANG ak']

  return (
    <section>
      <PageHead eyebrow={<><MessageCircle size={14} /> Demo</>} title="Try it on WhatsApp"
        subtitle="This simulates the WhatsApp conversation residents have. Nothing here is sent to a real phone." />
      <div className="grid2" style={{ alignItems: 'start' }}>
        <div>
          <div className="phone">
            <div className="phone-head">
              <Logo size={34} mark />
              <span>Nkabom Fix<small>{busy ? 'typing…' : 'online'}</small></span>
            </div>
            <div className="chat" aria-live="polite">
              <div className="chat-hint">Messages are simulated for this demo</div>
              {messages.map((m, i) => <div key={i} className={`bubble ${m.from}`}>{m.text}</div>)}
              <div ref={end} />
            </div>
            <form className="chat-input" onSubmit={send}>
              <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Type a message" aria-label="Message" />
              <button className="primary" disabled={busy} aria-label="Send"><SendHorizontal size={19} /></button>
            </form>
          </div>
          {quick.length > 0 && (
            <div className="quick-replies">
              {quick.map((q) => <button key={q} className="chip small" onClick={() => setText(q)}>{q}</button>)}
            </div>
          )}
        </div>
        <div className="card">
          <h2>What residents can send</h2>
          <ul className="plain small">
            <li><code>hi</code> shows the menu of problems. Reply with a number, share a location pin or landmark, then describe it.</li>
            <li><code>STATUS NKF-…</code> shows where a report is.</li>
            <li><code>RATE NKF-… 5</code> rates a fixed problem from 1 to 5.</li>
            <li><code>REOPEN NKF-…</code> reopens a problem that isn’t really fixed.</li>
            <li><code>LANG ak</code> switches replies to Twi (also <code>ee</code>, <code>gaa</code>, <code>ha</code>, <code>dag</code>, <code>fr</code>, <code>en</code>).</li>
          </ul>
          <details style={{ marginTop: '1rem' }}>
            <summary>Demo settings</summary>
            <div className="form-grid" style={{ marginTop: '0.75rem' }}>
              <label>Pretend phone number<input value={sender} onChange={(e) => setSender(e.target.value)} /></label>
              <label>Channel
                <select value={channel} onChange={(e) => setChannel(e.target.value)}>
                  <option value="mock_messaging">Mock messaging</option>
                  <option value="whatsapp">WhatsApp (simulated)</option>
                  <option value="ussd">USSD (simulated)</option>
                  <option value="sms">SMS (simulated)</option>
                </select>
              </label>
            </div>
          </details>
        </div>
      </div>
    </section>
  )
}
