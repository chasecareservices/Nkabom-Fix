const BASE = import.meta.env.VITE_API_BASE || '/api'
const TOKEN_KEY = 'nkabom_token'

/** Public URL of a fixer's profile or work picture (served without sign-in, cleaned of location data). */
export const photoUrl = (token) => `${BASE}/hire/photos/${encodeURIComponent(token)}`

export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (t) => (t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY))

// Plain-language messages that say what happened and what to do (Nielsen #9, WCAG 3.3.1/3.3.3).
const STATUS_HELP = {
  400: 'Something in the form is not right. Check your entries and try again.',
  401: 'Your sign-in has expired. Please sign in again.',
  403: 'Your account is not allowed to do this. Ask the coordinator if you need access.',
  404: 'We could not find that. Check the link or tracking ID and try again.',
  409: 'This was changed by someone else just now. Refresh the page and try again.',
  413: 'That file is too large. Choose a smaller photo (under 4 MB) and try again.',
  422: 'Something in the form is not right. Check your entries and try again.',
  429: 'Too many tries in a short time. Wait a minute, then try again.',
}

export function friendlyStatus(status) {
  if (STATUS_HELP[status]) return STATUS_HELP[status]
  if (status >= 500) return 'Our server had a problem, so nothing was saved. Please try again in a few minutes.'
  return 'Something went wrong. Please try again.'
}

function errorMessage(body, status) {
  // The server's own message is already written for people (e.g. "Incorrect login or password").
  if (status === 413 || status === 429) return STATUS_HELP[status]
  if (body && typeof body.detail === 'string' && status < 500) return body.detail
  if (body && Array.isArray(body.detail) && status === 422) {
    const fields = body.detail.map((d) => d.loc?.[d.loc.length - 1]).filter(Boolean)
    return fields.length ? `Please check: ${[...new Set(fields)].join(', ').replaceAll('_', ' ')}.` : friendlyStatus(422)
  }
  return friendlyStatus(status)
}

const TIMEOUT_MS = 45000

export async function api(path, { method = 'GET', body, form, raw, headers: extra } = {}) {
  const headers = { ...extra }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  let payload
  if (form) payload = form
  else if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), TIMEOUT_MS)
  let res
  try {
    res = await fetch(BASE + path, { method, headers, body: payload, signal: ctrl.signal })
  } catch (e) {
    const err = new Error(e.name === 'AbortError'
      ? 'The network is very slow and the request timed out. Check your data or Wi-Fi and try again.'
      : 'You seem to be offline. Check your data or Wi-Fi, then try again.')
    err.network = true // nothing came back: safe to keep and send again later
    throw err
  } finally {
    clearTimeout(timer)
  }
  if (raw) {
    if (!res.ok) throw new Error(friendlyStatus(res.status))
    return res
  }
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    if (res.status === 401 && token) {
      setToken(null)
      throw new Error(STATUS_HELP[401])
    }
    const err = new Error(errorMessage(data, res.status))
    err.status = res.status
    // The server or the hosting gateway is briefly unavailable: also worth sending again later.
    if ([502, 503, 504].includes(res.status)) err.network = true
    throw err
  }
  return data
}

/** Multipart report submission: JSON in `data`, optional photo file. */
export function submitReport(path, data, photo) {
  const form = new FormData()
  form.append('data', JSON.stringify(data))
  if (photo) form.append('photo', photo)
  return api(path, { method: 'POST', form })
}

/** Download a protected file (attachment, CSV) and open/save it. */
export async function downloadFile(path, filename) {
  const res = await api(path, { raw: true })
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  if (filename) a.download = filename
  else a.target = '_blank'
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 30000)
}
