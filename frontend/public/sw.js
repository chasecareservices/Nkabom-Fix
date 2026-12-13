/* Nkabom Fix service worker: lets the site and the report form open without signal.
 *
 * - Pages: network first, the saved copy when offline (the site is one page, so '/' serves every route).
 * - Built files (/assets/…, names change every release): saved the first time they load.
 * - Icons, fonts and pictures: the saved copy at once, refreshed in the background.
 * - The API is never cached, except the problem types and areas the report form needs.
 * Reports themselves are kept by the page (src/offline.js), not here.
 */
const VERSION = 'v1'
const SHELL = `nkabom-shell-${VERSION}`
const ASSETS = `nkabom-assets-${VERSION}`
const FORM_DATA = ['/api/config/categories', '/api/config/zones']
const MAX_ASSETS = 80

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(['/', '/site.webmanifest', '/favicon.svg', '/icon-192.png'])))
  self.skipWaiting()
})

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) if (![SHELL, ASSETS].includes(key)) await caches.delete(key)
    await self.clients.claim()
  })())
})

const SLOW_MS = 5000 // on a very weak signal, show the saved copy instead of waiting

async function networkFirst(request, cacheKey) {
  const cache = await caches.open(SHELL)
  const saved = await cache.match(cacheKey || request)
  const network = fetch(request).then(async (res) => {
    if (res.ok) await cache.put(cacheKey || request, res.clone())
    return res
  })
  if (!saved) return network
  const slow = new Promise((resolve) => setTimeout(() => resolve(saved), SLOW_MS))
  return Promise.race([network.catch(() => saved), slow])
}

async function trim(cache) {
  const keys = await cache.keys()
  for (const key of keys.slice(0, Math.max(0, keys.length - MAX_ASSETS))) await cache.delete(key)
}

async function cacheFirst(request) {
  const cache = await caches.open(ASSETS)
  const saved = await cache.match(request)
  if (saved) return saved
  const res = await fetch(request)
  if (res.ok) {
    await cache.put(request, res.clone())
    trim(cache)
  }
  return res
}

async function staleWhileRevalidate(event) {
  const cache = await caches.open(ASSETS)
  const saved = await cache.match(event.request)
  const fresh = fetch(event.request).then(async (res) => {
    if (res.ok) await cache.put(event.request, res.clone())
    return res
  })
  if (saved) {
    event.waitUntil(fresh.catch(() => {}))
    return saved
  }
  return fresh
}

self.addEventListener('fetch', (event) => {
  const { request } = event
  if (request.method !== 'GET') return
  const url = new URL(request.url)
  if (url.origin !== self.location.origin) {
    // Fonts from Google are fine to keep; everything else from other sites goes straight to the network.
    if (url.hostname === 'fonts.gstatic.com') event.respondWith(cacheFirst(request))
    return
  }
  if (url.pathname.startsWith('/api/')) {
    if (FORM_DATA.includes(url.pathname)) event.respondWith(networkFirst(request))
    return
  }
  if (request.mode === 'navigate') {
    event.respondWith(networkFirst(request, '/'))
    return
  }
  if (url.pathname.startsWith('/assets/')) {
    event.respondWith(cacheFirst(request))
    return
  }
  if (/\.(png|svg|ico|webp|jpe?g|woff2?|webmanifest)$/.test(url.pathname)) event.respondWith(staleWhileRevalidate(event))
})
