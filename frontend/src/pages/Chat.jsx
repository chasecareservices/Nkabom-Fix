import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'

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

  return (
    <section className="card narrow">
      <h1>Messaging demo</h1>
      <p className="muted small">Simulates the WhatsApp / USSD flow. Send “hi” to start, or “STATUS NKF-…” to check a report.</p>
      <div className="row">
        <label>From number<input value={sender} onChange={(e) => setSender(e.target.value)} /></label>
        <label>Channel
          <select value={channel} onChange={(e) => setChannel(e.target.value)}>
            <option value="mock_messaging">Mock messaging</option>
            <option value="whatsapp">WhatsApp (simulated)</option>
            <option value="ussd">USSD (simulated)</option>
            <option value="sms">SMS (simulated)</option>
          </select>
        </label>
      </div>
      <div className="chat">
        {messages.map((m, i) => <div key={i} className={`bubble ${m.from}`}>{m.text}</div>)}
        <div ref={end} />
      </div>
      <form className="row" onSubmit={send}>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Type a message" aria-label="Message" />
        <button className="primary" disabled={busy}>Send</button>
      </form>
    </section>
  )
}
