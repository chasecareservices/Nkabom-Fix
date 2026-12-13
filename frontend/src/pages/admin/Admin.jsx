import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../../api.js'
import { useAuth } from '../../auth.jsx'
import { fmtDate } from '../../labels.js'
import ConfigTable from './ConfigTable.jsx'
import { PageHead } from '../../components/ui.jsx'

const ORG_TYPES = ['municipal', 'utility', 'waste_operator', 'facility', 'zone_team', 'coordination']
  .map((v) => ({ value: v, label: v.replace('_', ' ') }))
const ROLES = ['coordinator', 'steward', 'responder', 'verifier', 'oversight', 'admin'].map((v) => ({ value: v, label: v }))

// Partner readiness checklist (same keys as the server's services/partners.py READINESS).
const READINESS = [
  ['agreement_signed', 'Partnership agreement signed'],
  ['schedule_agreed', 'Service schedule agreed (categories, areas, targets)'],
  ['focal_people', 'Dispatch and responder contacts named'],
  ['escalation_contact', 'Escalation contact named'],
  ['backup_contact', 'Backup contact named'],
  ['staff_trained', 'Staff trained on Nkabom Fix'],
  ['test_passed', 'A test ticket went through end to end'],
]
const CONTACT_ROLES = [
  ['service_owner', 'Accountable service owner'], ['dispatch', 'Dispatch focal person'],
  ['responder', 'Operational responder'], ['escalation', 'Escalation focal person'], ['backup', 'Backup contact'],
].map(([value, label]) => ({ value, label }))

const POLYGON_HINT = '{"type":"Polygon","coordinates":[[[-0.21,5.55],[-0.19,5.55],[-0.19,5.57],[-0.21,5.57],[-0.21,5.55]]]}'

export default function Admin() {
  const { hasRole, user } = useAuth()
  const isAdmin = user.role === 'admin'
  const tabs = [
    ['zones', 'Zones'], ['categories', 'Categories'], ['organizations', 'Organizations'], ['contacts', 'Partner contacts'],
    ['routes', 'Routing'], ['sla', 'Deadlines'],
    ['templates', 'Messages'], ...(isAdmin ? [['users', 'Users'], ['audit', 'Audit log']] : []),
  ]
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') || 'zones'
  const [orgs, setOrgs] = useState([])
  const [cats, setCats] = useState([])
  const [zones, setZones] = useState([])
  const [today] = useState(() => new Date().toISOString().slice(0, 10))

  // Option lists for selects; refreshed when switching tabs so new entries appear.
  useEffect(() => {
    api('/admin/organizations').then(setOrgs)
    api('/admin/categories').then(setCats)
    api('/admin/zones').then(setZones)
  }, [tab])

  if (!hasRole('coordinator')) return <p className="error" role="alert">Only coordinators and admins can change configuration.</p>
  const orgOptions = orgs.map((o) => ({ value: o.id, label: o.name + (o.active ? '' : ' (inactive)') }))
  const catOptions = cats.map((c) => ({ value: c.id, label: c.name }))
  const zoneOptions = zones.map((z) => ({ value: z.id, label: z.name }))

  return (
    <section>
      <PageHead title="Settings" subtitle="Zones, problem types, fixers, deadlines, messages and people for this pilot." />
      <div className="tabs" role="tablist">
        {tabs.map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? 'tab active' : 'tab'}
            onClick={() => setParams({ tab: k })}>{label}</button>
        ))}
      </div>

      {tab === 'zones' && (
        <ConfigTable title="Zones" path="/admin/zones"
          intro="Reports with coordinates are placed in the zone whose boundary contains them. Deactivate a zone instead of deleting it."
          empty={{ name: '', code: '', population_estimate: '', boundary_geometry: '', active: true }}
          fields={[
            { key: 'name', label: 'Name', type: 'text', required: true },
            { key: 'code', label: 'Code', type: 'text', required: true, placeholder: 'Z02' },
            { key: 'population_estimate', label: 'Population', type: 'number' },
            { key: 'active', label: 'Active', type: 'checkbox' },
            { key: 'boundary_geometry', label: 'Boundary (GeoJSON Polygon, [longitude, latitude])', type: 'json',
              placeholder: POLYGON_HINT, help: 'Tip: draw it at geojson.io and paste the "geometry" part here.' },
          ]}
          display={{ boundary_geometry: (r) => (r.boundary_geometry ? 'set' : '—') }}
        />
      )}

      {tab === 'categories' && (
        <ConfigTable title="Categories" path="/admin/categories"
          intro="Sensitive categories are hidden from the public status page. Community-resolvable categories can go to Track B."
          empty={{ code: '', name: '', default_severity: 3, community_resolvable: false, sensitive: false, default_organization_id: '', active: true }}
          fields={[
            { key: 'name', label: 'Name', type: 'text', required: true },
            { key: 'code', label: 'Code', type: 'text', required: true, placeholder: 'lowercase_with_underscores' },
            { key: 'default_severity', label: 'Severity (1–5)', type: 'number', required: true },
            { key: 'default_organization_id', label: 'Usual responder', type: 'select', numeric: true, options: orgOptions },
            { key: 'community_resolvable', label: 'Community-resolvable (Track B)', type: 'checkbox' },
            { key: 'sensitive', label: 'Sensitive (hide from public)', type: 'checkbox' },
            { key: 'active', label: 'Active', type: 'checkbox' },
          ]}
        />
      )}

      {tab === 'organizations' && (
        <ConfigTable title="Organizations" path="/admin/organizations"
          intro="Departments, utilities, operators, facility managers and zone repair teams that receive tickets."
          empty={{ name: '', type: 'municipal', contact_details: '', active: true }}
          rowNote={<p className="small muted">A partner gets real tickets only when every readiness item is ticked.
            Until then you can send it test tickets to try the hand-off. Name its people under Partner contacts.</p>}
          fields={[
            { key: 'name', label: 'Name', type: 'text', required: true },
            { key: 'type', label: 'Type', type: 'select', required: true, options: ORG_TYPES },
            { key: 'ready', label: 'Ready for real tickets', type: 'checkbox', listOnly: true },
            { key: 'contact_details', label: 'Contact details', type: 'textarea', hideInList: true },
            { key: 'active', label: 'Active', type: 'checkbox' },
            ...READINESS.map(([k, label]) => ({ key: `ready_${k}`, label, type: 'checkbox', hideInList: true, wideRow: true })),
          ]}
          fromRow={(row) => ({ ...row, ...Object.fromEntries(READINESS.map(([k]) => [`ready_${k}`, Boolean(row.readiness?.[k])])) })}
          toBody={(body) => {
            const out = { name: body.name, type: body.type, contact_details: body.contact_details || null, active: body.active }
            out.readiness = Object.fromEntries(READINESS.map(([k]) => [k, Boolean(body[`ready_${k}`])]))
            return out
          }}
          display={{ ready: (r) => (r.ready ? 'Yes' : `No (${READINESS.filter(([k]) => !r.readiness?.[k]).length} to do)`) }}
        />
      )}

      {tab === 'contacts' && (
        <ConfigTable title="Partner contacts" path="/admin/partner-contacts" canDelete
          intro="Named people at each partner. Escalation contacts are messaged when a ticket misses a stage or its repair target; the service owner when it reaches oversight. They need no Nkabom Fix account."
          empty={{ organization_id: '', role: 'dispatch', name: '', phone: '', email: '', active: true }}
          fields={[
            { key: 'organization_id', label: 'Organization', type: 'select', numeric: true, required: true, options: orgOptions },
            { key: 'role', label: 'Role', type: 'select', required: true, options: CONTACT_ROLES },
            { key: 'name', label: 'Name', type: 'text', required: true },
            { key: 'phone', label: 'Phone (WhatsApp or SMS)', type: 'text', placeholder: '+233 24 400 0000' },
            { key: 'email', label: 'Email', type: 'text' },
            { key: 'active', label: 'Active', type: 'checkbox' },
          ]}
          toBody={(b) => ({ ...b, phone: b.phone || null, email: b.email || null })}
        />
      )}

      {tab === 'routes' && (
        <ConfigTable title="Routing" path="/admin/routes"
          intro="Who receives each problem type, per area and kind of asset. The most specific rule wins: an area rule beats an all-areas rule, and an asset rule beats an any-asset rule. Tickets keep the rule that applied when they were assigned. Without a rule, the category's usual responder is suggested."
          empty={{ category_id: '', zone_id: '', asset_class: '', organization_id: '', effective_from: today, approval_reference: '', notes: '', active: true }}
          fields={[
            { key: 'category_id', label: 'Category', type: 'select', numeric: true, required: true, options: catOptions },
            { key: 'zone_id', label: 'Area', type: 'select', numeric: true, options: zoneOptions, help: 'Leave empty for every area.' },
            { key: 'asset_class', label: 'Kind of asset', type: 'text', placeholder: 'e.g. Urban water network',
              help: 'Optional. Staff pick it when assigning, e.g. urban network vs community system.' },
            { key: 'organization_id', label: 'Receives it', type: 'select', numeric: true, required: true, options: orgOptions },
            { key: 'effective_from', label: 'In force from', type: 'date', required: true },
            { key: 'approval_reference', label: 'Partner approval', type: 'text', placeholder: 'e.g. MOU signed 10 Jan 2027' },
            { key: 'notes', label: 'Notes', type: 'textarea', hideInList: true },
            { key: 'active', label: 'Active', type: 'checkbox' },
          ]}
          display={{ zone_id: (r) => zones.find((z) => z.id === r.zone_id)?.name || 'All areas', asset_class: (r) => r.asset_class || 'Any' }}
        />
      )}

      {tab === 'sla' && (
        <ConfigTable title="Deadlines" path="/admin/sla-policies" canDelete
          intro="Clocks that start when a ticket is assigned: accept or decline, first action (visit, work order or update), and the repair target. Until a partner agrees them, treat them as internal follow-up clocks, not promises to residents. A policy with no organization type is the default for that category."
          empty={{ category_id: '', organization_type: '', duration_hours: 72, remind_before_hours: 12, oversight_after_overdue_hours: 48, accept_within_hours: 48, first_action_within_hours: '' }}
          fields={[
            { key: 'category_id', label: 'Category', type: 'select', numeric: true, required: true, options: catOptions },
            { key: 'organization_type', label: 'Organization type', type: 'select', options: ORG_TYPES },
            { key: 'accept_within_hours', label: 'Accept or decline within (hours)', type: 'number',
              help: 'Leave empty for no accept clock.' },
            { key: 'first_action_within_hours', label: 'First action within (hours)', type: 'number',
              help: 'Leave empty for no first-action clock.' },
            { key: 'duration_hours', label: 'Repair target (hours)', type: 'number', required: true },
            { key: 'remind_before_hours', label: 'Remind responder (hours before)', type: 'number', required: true },
            { key: 'oversight_after_overdue_hours', label: 'Escalate to oversight (hours overdue)', type: 'number',
              help: 'Leave empty to never escalate to oversight.' },
          ]}
          display={{ organization_type: (r) => r.organization_type?.replace('_', ' ') || 'any (default)' }}
        />
      )}

      {tab === 'templates' && <Templates />}

      {tab === 'users' && isAdmin && (
        <ConfigTable title="Users" path="/admin/users"
          intro="Staff and steward accounts. Responders must belong to an organization. Disable accounts instead of deleting them."
          empty={{ name: '', phone_or_email: '', alert_phone: '', role: 'steward', organization_id: '', password: '', status: 'active' }}
          fields={[
            { key: 'name', label: 'Name', type: 'text', required: true },
            { key: 'phone_or_email', label: 'Login (email or phone)', type: 'text', required: true, createOnly: true, showInList: true },
            { key: 'alert_phone', label: 'WhatsApp number for job alerts', type: 'text', showInList: true,
              placeholder: '+233 24 400 0000' },
            { key: 'role', label: 'Role', type: 'select', required: true, options: ROLES },
            { key: 'organization_id', label: 'Organization', type: 'select', numeric: true, options: orgOptions },
            { key: 'status', label: 'Status', type: 'select', required: true, editOnly: true, showInList: true,
              options: [{ value: 'active', label: 'active' }, { value: 'disabled', label: 'disabled' }] },
            { key: 'password', label: 'Password (at least 12 characters)', type: 'password', required: true, createOnly: true },
            { key: 'new_password', label: 'Reset password (optional)', type: 'password', editOnly: true },
          ]}
        />
      )}

      {tab === 'audit' && isAdmin && <AuditLog />}
    </section>
  )
}

function Templates() {
  const [rows, setRows] = useState([])
  const [placeholders, setPlaceholders] = useState([])
  const [drafts, setDrafts] = useState({})
  const [msg, setMsg] = useState({})

  const load = () => api('/admin/templates').then((t) => {
    setRows(t)
    setDrafts(Object.fromEntries(t.map((r) => [r.key, r.body])))
  })
  useEffect(() => {
    load()
    api('/admin/templates/placeholders').then(setPlaceholders)
  }, [])

  const save = async (key) => {
    try {
      await api(`/admin/templates/${key}`, { method: 'PUT', body: { body: drafts[key] } })
      setMsg({ ...msg, [key]: { ok: 'Saved.' } })
      load()
    } catch (e) {
      setMsg({ ...msg, [key]: { err: e.message } })
    }
  }
  const reset = async (key) => {
    await api(`/admin/templates/${key}`, { method: 'DELETE' })
    setMsg({ ...msg, [key]: { ok: 'Reset to default.' } })
    load()
  }

  return (
    <section>
      <h2>Message templates</h2>
      <p className="muted small">Wording of every message the system sends. Available placeholders:{' '}
        {placeholders.map((p) => <code key={p}>{`{${p}}`}</code>).reduce((a, b) => [a, ' ', b], [])}.
        Keep resident messages short — SMS is 160 characters.</p>
      {rows.map((r) => {
        const changed = drafts[r.key] !== r.body
        return (
          <div className="card" key={r.key}>
            <div className="row space">
              <strong>{r.key.replaceAll('_', ' ')}</strong>
              <span className="small muted">{r.customized ? 'customized' : 'default'} · {drafts[r.key]?.length ?? 0} chars</span>
            </div>
            <textarea rows={2} value={drafts[r.key] ?? ''} onChange={(e) => setDrafts({ ...drafts, [r.key]: e.target.value })} />
            {r.customized && <p className="small muted">Default: {r.default_body}</p>}
            <div className="row">
              <button className="secondary small" disabled={!changed} onClick={() => save(r.key)}>Save</button>
              {r.customized && <button className="link small" onClick={() => reset(r.key)}>Reset to default</button>}
              {msg[r.key]?.ok && <span className="small">{msg[r.key].ok}</span>}
              {msg[r.key]?.err && <span className="small error">{msg[r.key].err}</span>}
            </div>
          </div>
        )
      })}
    </section>
  )
}

function AuditLog() {
  const [rows, setRows] = useState([])
  const [error, setError] = useState('')
  useEffect(() => { api('/admin/audit-log?limit=300').then(setRows).catch((e) => setError(e.message)) }, [])
  return (
    <section>
      <h2>Audit log</h2>
      <p className="muted small">Sensitive actions: configuration changes, user changes, priority overrides, and every view of a reporter's contact details.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="table-wrap">
        <table>
          <thead><tr><th>When</th><th>Who</th><th>Action</th><th>Target</th><th>Detail</th></tr></thead>
          <tbody>
            {rows.map((a) => (
              <tr key={a.id}>
                <td className="nowrap small">{fmtDate(a.created_at)}</td><td>{a.actor_name || 'system'}</td>
                <td>{a.action.replaceAll('_', ' ')}</td><td>{a.target_type}{a.target_id ? ` #${a.target_id}` : ''}</td>
                <td className="small">{a.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
