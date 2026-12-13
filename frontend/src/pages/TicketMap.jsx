import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { api } from '../api.js'
import { STATUS_LABELS, dueText } from '../labels.js'

// Marker colour = what a coordinator should look at first.
const MAP_LEGEND = [
  ['overdue', '#b3261e', 'Overdue'],
  ['due_soon', '#d97706', 'Due within 24 h'],
  ['triage', '#7c3aed', 'Needs triage'],
  ['working', '#2563eb', 'Assigned / in progress'],
  ['verify', '#0d9488', 'Awaiting verification'],
  ['closed', '#6b7280', 'Closed / rejected'],
]
const COLOR = Object.fromEntries(MAP_LEGEND.map(([k, c]) => [k, c]))

function bucket(t) {
  if (t.sla_state === 'overdue') return 'overdue'
  if (t.sla_state === 'due_soon') return 'due_soon'
  if (['new', 'needs_review', 'reopened'].includes(t.status)) return 'triage'
  if (t.status === 'resolved_pending_verification') return 'verify'
  if (['closed', 'rejected'].includes(t.status)) return 'closed'
  return 'working'
}

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c])

/** Coordinator map: zone boundaries plus tickets with coordinates. Tickets with only a landmark are listed below. */
export default function TicketMap({ tickets }) {
  const el = useRef(null)
  const map = useRef(null)
  const layer = useRef(null)
  const nav = useNavigate()
  const [zones, setZones] = useState([])

  useEffect(() => { api('/config/zones').then(setZones).catch(() => {}) }, [])

  // Create the map once.
  useEffect(() => {
    const m = L.map(el.current, { zoomControl: true })
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(m)
    m.setView([0, 0], 2)
    layer.current = L.layerGroup().addTo(m)
    map.current = m
    // Ticket links in popups use client-side navigation.
    const onClick = (e) => {
      const a = e.target.closest('a[data-ticket]')
      if (a) {
        e.preventDefault()
        nav(`/staff/tickets/${a.dataset.ticket}`)
      }
    }
    el.current.addEventListener('click', onClick)
    const node = el.current
    return () => {
      node.removeEventListener('click', onClick)
      m.remove()
    }
  }, [nav])

  // Redraw zones and markers when data changes.
  useEffect(() => {
    const m = map.current
    const g = layer.current
    if (!m || !g) return
    g.clearLayers()
    const bounds = L.latLngBounds([])
    const zoneBounds = []
    for (const z of zones) {
      const geo = z.boundary_geometry
      const rings = geo?.type === 'Polygon' ? [geo.coordinates[0]] : geo?.type === 'MultiPolygon' ? geo.coordinates.map((p) => p[0]) : []
      if (!rings.length) continue
      const poly = L.polygon(rings.map((r) => r.map(([lng, lat]) => [lat, lng])),
        { color: '#0f5c4c', weight: 2, fillOpacity: 0.04, interactive: false }).addTo(g)
      poly.bindTooltip(z.name, { permanent: false })
      zoneBounds.push(poly.getBounds())
    }
    for (const t of tickets) {
      if (t.latitude == null) continue
      const color = COLOR[bucket(t)]
      const people = t.confirmations + (t.affected || 0)
      const radius = Math.min(14, 6 + (people - 1) * 2) // more people affected → bigger dot
      L.circleMarker([t.latitude, t.longitude], { radius, color: '#fff', weight: 1.5, fillColor: color, fillOpacity: 0.9 })
        .bindPopup(
          `<strong><a href="/staff/tickets/${t.id}" data-ticket="${t.id}">${esc(t.public_tracking_id)}</a></strong><br>` +
          `${esc(t.category.name)}<br>${esc(STATUS_LABELS[t.status])}` +
          (t.assigned_organization_name ? `<br>${esc(t.assigned_organization_name)}` : '') +
          (['on_track', 'due_soon', 'overdue'].includes(t.sla_state) ? `<br>${esc(dueText(t.sla_due_at))}` : '') +
          `<br><span style="color:#5d6b66">${t.confirmations} report(s)` +
          (t.affected ? ` · ${t.affected} affected too` : '') + '</span>',
        )
        .addTo(g)
      bounds.extend([t.latitude, t.longitude])
    }
    // Fit the reports; with none yet, the smallest zone (Greater Accra, not the whole continent).
    if (!bounds.isValid() && zoneBounds.length) {
      const area = (b) => (b.getNorth() - b.getSouth()) * (b.getEast() - b.getWest())
      bounds.extend(zoneBounds.reduce((a, b) => (area(b) < area(a) ? b : a)))
    }
    if (bounds.isValid()) m.fitBounds(bounds.pad(0.1), { maxZoom: 17, animate: false })
  }, [tickets, zones])

  const noCoords = tickets.filter((t) => t.latitude == null)
  return (
    <div>
      <div ref={el} className="ticket-map" role="region" aria-label="Map of tickets" />
      <ul className="legend">
        {MAP_LEGEND.map(([k, c, label]) => (
          <li key={k}><span className="dot" style={{ background: c }} />{label}</li>
        ))}
        <li className="muted">Bigger dot = more reports</li>
      </ul>
      {noCoords.length > 0 && (
        <p className="small muted">
          {noCoords.length} ticket(s) have only a landmark and are not on the map:{' '}
          {noCoords.map((t, i) => (
            <span key={t.id}>{i > 0 && ', '}<a href={`/staff/tickets/${t.id}`} onClick={(e) => { e.preventDefault(); nav(`/staff/tickets/${t.id}`) }}>
              {t.public_tracking_id}</a> ({t.location_text || 'no location'})</span>
          ))}
        </p>
      )}
    </div>
  )
}
