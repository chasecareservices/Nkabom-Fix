const BASE = import.meta.env.VITE_API_BASE || '/api'
const TOKEN_KEY = 'nkabom_token'

export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (t) => (t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY))

function errorMessage(body, status) {
  if (!body) return `Request failed (${status})`
  if (typeof body.detail === 'string') return body.detail
  if (Array.isArray(body.detail)) return body.detail.map((d) => d.msg).join('; ')
  return `Request failed (${status})`
}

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
  const res = await fetch(BASE + path, { method, headers, body: payload })
  if (raw) {
    if (!res.ok) throw new Error(`Request failed (${res.status})`)
    return res
  }
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    if (res.status === 401 && token) setToken(null)
    throw new Error(errorMessage(data, res.status))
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
