/**
 * Reports that could not be sent (no signal, network dropped) wait on the phone and are sent automatically.
 *
 * - Kept in IndexedDB so a photo survives closing the browser.
 * - Each report carries a random `client_ref`; the server stores a report only once even if it arrives twice
 *   (for example when the answer was lost on a weak connection).
 * - Sending is retried when the phone comes back online, when the page is opened or shown again, and every
 *   minute while something is waiting.
 */
import { useSyncExternalStore } from 'react'
import { submitReport } from './api.js'

const DB_NAME = 'nkabom-offline'
const STORE = 'outbox'
const SENT_KEY = 'nkabom_sent_offline'
const RETRY_MS = 60000

export const offlineSupported = typeof indexedDB !== 'undefined'

/** Random id, URL-safe, for client_ref and the "affects me too" device id. */
export function randomId(prefix = '') {
  const bytes = new Uint8Array(16)
  crypto.getRandomValues(bytes)
  return prefix + Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
}

// ------------------------------------------------------------------ IndexedDB (tiny wrapper)
let dbPromise
function openDb() {
  dbPromise ||= new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1)
    req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: 'id' })
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
  return dbPromise
}

async function tx(mode, fn) {
  const db = await openDb()
  return new Promise((resolve, reject) => {
    const t = db.transaction(STORE, mode)
    const out = fn(t.objectStore(STORE))
    t.oncomplete = () => resolve(out?.result)
    t.onerror = () => reject(t.error)
    t.onabort = () => reject(t.error)
  })
}

const allItems = () => tx('readonly', (s) => s.getAll())
const putItem = (item) => tx('readwrite', (s) => s.put(item))
const deleteItem = (id) => tx('readwrite', (s) => s.delete(id))

// ------------------------------------------------------------------ store for the UI
const readSent = () => {
  try { return JSON.parse(localStorage.getItem(SENT_KEY)) || [] } catch { return [] }
}
let state = { pending: [], sent: readSent(), sending: false }
const listeners = new Set()
function update(patch) {
  state = { ...state, ...patch }
  listeners.forEach((l) => l())
}
const subscribe = (l) => { listeners.add(l); return () => listeners.delete(l) }

/** { pending: [...], sent: [...], sending } — pending items carry no photo data, only `hasPhoto`. */
export function useOutbox() {
  return useSyncExternalStore(subscribe, () => state)
}

const summary = ({ id, path, created_at, label, hasPhoto, error }) => ({ id, path, created_at, label, hasPhoto, error })

async function refresh() {
  if (!offlineSupported) return
  const items = (await allItems()).sort((a, b) => a.created_at.localeCompare(b.created_at))
  update({ pending: items.map(summary) })
}

/** Keep a report on the phone to send later. `label` is a short text for the banner (e.g. the category). */
export async function queueReport(path, data, photo, label) {
  const item = {
    id: data.client_ref, path, data, label, created_at: new Date().toISOString(),
    photo: photo || null, photoName: photo?.name || null, hasPhoto: Boolean(photo), error: null,
  }
  await putItem(item)
  await refresh()
  scheduleRetry()
}

export async function discardQueued(id) {
  await deleteItem(id)
  await refresh()
}

export function dismissSent(id) {
  const sent = state.sent.filter((s) => s.id !== id)
  localStorage.setItem(SENT_KEY, JSON.stringify(sent))
  update({ sent })
}

// ------------------------------------------------------------------ sending
let flushing = null
/** Send every waiting report, oldest first. Stops at the first network failure (still offline). */
export function flushOutbox() {
  if (!offlineSupported) return Promise.resolve()
  flushing ||= (async () => {
    update({ sending: true })
    try {
      for (const item of (await allItems()).sort((a, b) => a.created_at.localeCompare(b.created_at))) {
        if (item.error) continue // refused by the server: the person decides (shown in the banner)
        const photo = item.photo ? new File([item.photo], item.photoName || 'photo.jpg', { type: item.photo.type }) : null
        try {
          const res = await submitReport(item.path, item.data, photo)
          const sent = [{ id: item.id, label: item.label, tracking_id: res.tracking_id,
            attached: res.attached_to_existing, sent_at: new Date().toISOString() }, ...state.sent].slice(0, 10)
          localStorage.setItem(SENT_KEY, JSON.stringify(sent))
          await deleteItem(item.id)
          update({ sent })
        } catch (err) {
          if (err.network) break
          await putItem({ ...item, error: err.message })
        }
      }
    } finally {
      await refresh()
      update({ sending: false })
      flushing = null
      scheduleRetry()
    }
  })()
  return flushing
}

let timer = null
function scheduleRetry() {
  clearTimeout(timer)
  if (state.pending.some((p) => !p.error)) timer = setTimeout(flushOutbox, RETRY_MS)
}

/** Call once at start-up. */
export function startOutbox() {
  if (!offlineSupported) return
  refresh().then(flushOutbox).catch(() => {})
  window.addEventListener('online', () => flushOutbox())
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') flushOutbox()
  })
}

// ------------------------------------------------------------------ "affects me too" on this device
const DEVICE_KEY = 'nkabom_device'
const BACKED_KEY = 'nkabom_affected'

/** Random id kept on this phone only for "affects me too". Not linked to a name or number. */
export function deviceId() {
  let id = localStorage.getItem(DEVICE_KEY)
  if (!id) {
    id = randomId('d')
    localStorage.setItem(DEVICE_KEY, id)
  }
  return id
}

export function backedRefs() {
  try { return new Set(JSON.parse(localStorage.getItem(BACKED_KEY)) || []) } catch { return new Set() }
}

export function setBacked(ref, on) {
  const refs = backedRefs()
  if (on) refs.add(ref)
  else refs.delete(ref)
  localStorage.setItem(BACKED_KEY, JSON.stringify([...refs].slice(-500)))
}
