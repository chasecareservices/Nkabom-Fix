import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import './index.css'
import '@fontsource-variable/plus-jakarta-sans/wght.css'
import App from './App.jsx'
import { AuthProvider } from './auth.jsx'
import { startOutbox } from './offline.js'

startOutbox()

// Keeps the site and the report form working without signal (public/sw.js). Production only:
// in development it would serve stale files.
if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}))
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <App />
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
)
