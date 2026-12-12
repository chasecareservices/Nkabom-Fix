import { Languages } from 'lucide-react'
import { useState } from 'react'

// Website translation through the Google Translate widget. Nothing is loaded from Google until the
// visitor clicks "Translate", so pages stay private and fast for everyone else.
// Google no longer offers this widget for new sites but it still works; if it stops, the browser's
// own translate feature (Chrome: right-click → Translate) does the same job.
// Codes follow Google Translate. Check each one shows up for your pilot languages.
const LANGUAGES = 'en,ak,ee,gaa,ha,dag,fr'
const SCRIPT = 'https://translate.google.com/translate_a/element.js?cb=nkfTranslateInit'

export default function TranslateMenu() {
  const [state, setState] = useState('idle') // idle | loading | ready | failed

  function load() {
    setState('loading')
    window.nkfTranslateInit = () => {
      new window.google.translate.TranslateElement(
        { pageLanguage: 'en', includedLanguages: LANGUAGES, autoDisplay: false },
        'nkf-translate',
      )
      setState('ready')
    }
    const s = document.createElement('script')
    s.src = SCRIPT
    s.async = true
    s.onerror = () => setState('failed')
    document.body.appendChild(s)
  }

  return (
    <span className="translate-menu" translate="no">
      {state === 'idle' && <button className="translate-btn" onClick={load} title="Translate this website"><Languages size={16} aria-hidden="true" /> Translate</button>}
      {state === 'loading' && <span className="muted small">Loading…</span>}
      {state === 'failed' && <span className="muted small" title="Use your browser's Translate option">Translate unavailable</span>}
      <span id="nkf-translate" />
    </span>
  )
}
