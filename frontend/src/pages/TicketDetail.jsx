import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, downloadFile } from '../api.js'
import { useAuth } from '../auth.jsx'
import {
  AlertTriangle, ArrowLeft, Building, CheckCircle2, FileImage, FlaskConical, History, MapPin, Paperclip, Star, Users, Zap,
} from 'lucide-react'
import { CategoryIcon, Loading, StatusPill } from '../components/ui.jsx'
import { SLA_LABELS, STATUS_LABELS, TRANSITION_LABELS, dueText, fmtDate } from '../labels.js'

export default function TicketDetail() {
  const { id } = useParams()
  const { user, hasRole } = useAuth()
  const [t, setT] = useState(null)
  const [history, setHistory] = useState([])
  const [error, setError] = useState('')
  const [flash, setFlash] = useState('')

  const load = useCallback(async () => {
    try {
      const [ticket, hist] = await Promise.all([api(`/tickets/${id}`), api(`/tickets/${id}/history`)])
      setT(ticket)
      setHistory(hist)
    } catch (e) {
      setError(e.message)
    }
  }, [id])
  useEffect(() => { load() }, [load])

  /** Run an action, show its error or a confirmation, then reload. */
  const run = async (fn, okMsg) => {
    setError('')
    setFlash('')
    try {
      await fn()
      setFlash(okMsg)
      await load()
      return true
    } catch (e) {
      setError(e.message)
      return false
    }
  }

  if (!t) return error ? <p className="error" role="alert">{error}</p> : <Loading />
  const isCoord = hasRole('coordinator')
  const canVerify = hasRole('coordinator', 'verifier') && t.status === 'resolved_pending_verification'
  const readOnly = user.role === 'oversight'

  const slaLive = ['on_track', 'due_soon', 'overdue'].includes(t.sla_state)

  return (
    <section>
      <Link to="/staff/queue" className="back"><ArrowLeft size={16} /> Back to tickets</Link>
      <div className="ticket-head">
        <CategoryIcon code={t.category.code} chip />
        <div>
          <h1>{t.public_tracking_id}</h1>
          <div className="muted small">{t.category.name} · reported {fmtDate(t.created_at)} via {t.source_channel}</div>
        </div>
        <div className="meta">
          {t.is_test && <span className="badge"><FlaskConical size={12} /> Test ticket</span>}
          {t.escalation_level > 0 && <span className="badge warn"><AlertTriangle size={12} /> Escalated L{t.escalation_level}</span>}
          <StatusPill status={t.status} big />
        </div>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {flash && <p className="notice" role="status"><CheckCircle2 size={18} style={{ flexShrink: 0, marginTop: 2 }} />{flash}</p>}
      {t.merged_into_id && <p className="notice gold">Merged into <Link to={`/staff/tickets/${t.merged_into_id}`}>ticket #{t.merged_into_id}</Link>.</p>}
      {(error || flash || t.merged_into_id) && <div style={{ height: '1rem' }} />}

      <div className="detail-grid">
        <div>
          <div className="card">
            <p style={{ fontSize: '1.05rem' }}>{t.description}</p>
            <hr className="divider" />
            <dl>
              <dt>Location</dt>
              <dd>{t.location_text || '—'}{t.latitude != null && (
                <> · <a href={`https://www.openstreetmap.org/?mlat=${t.latitude}&mlon=${t.longitude}#map=18/${t.latitude}/${t.longitude}`}
                  target="_blank" rel="noreferrer"><MapPin size={13} style={{ verticalAlign: '-1px' }} /> {t.latitude.toFixed(5)}, {t.longitude.toFixed(5)}</a></>
              )}</dd>
              <dt>Reports</dt><dd>{t.confirmations} {t.confirmations === 1 ? 'person' : 'people'}</dd>
              {t.affected > 0 && <><dt>Affects them too</dt><dd>{t.affected} {t.affected === 1 ? 'neighbour' : 'neighbours'} <span className="muted small">(tapped on the public page)</span></dd></>}
              <dt>Priority</dt><dd><strong>{t.priority_score}</strong> <span className="muted small">{t.priority_reason}</span></dd>
              <dt>Assigned to</dt><dd>{t.assigned_organization_name || <span className="muted">Unassigned</span>}{t.resolution_track && <span className="badge">Track {t.resolution_track}</span>}</dd>
              <dt>Repair target</dt><dd className={`sla sla-${t.sla_state}`}>{SLA_LABELS[t.sla_state]}{t.sla_due_at && <span style={{ fontWeight: 500 }}> · {fmtDate(t.sla_due_at)}</span>}
                {slaLive && <span style={{ fontWeight: 500 }}> ({dueText(t.sla_due_at)})</span>}</dd>
              {t.reopen_count > 0 && <><dt>Reopened</dt><dd>{t.reopen_count}×</dd></>}
            </dl>
          </div>

          {t.assigned_organization_id && <PartnerCard key={t.partner_reference || ''} ticket={t} run={run} canEditRef={!readOnly && hasRole('coordinator', 'responder')} />}

          {isCoord && t.possible_duplicate && <Duplicates ticket={t} run={run} />}

          <div className="card">
            <div className="card-head"><h2><Users size={19} color="var(--green-600)" /> Reports <span className="badge">{t.reports.length}</span></h2></div>
            <ul className="plain">
              {t.reports.map((r) => <ReportRow key={r.id} ticket={t} report={r} canReveal={isCoord} />)}
            </ul>
          </div>

          {t.attachments.length > 0 && (
            <div className="card">
              <div className="card-head"><h2><Paperclip size={19} color="var(--green-600)" /> Photos &amp; evidence</h2></div>
              <ul className="plain">
                {t.attachments.map((a) => (
                  <li key={a.id} className="row" style={{ margin: 0 }}>
                    <span className="icon-chip sm"><FileImage size={17} /></span>
                    <span style={{ flex: 1, minWidth: 0 }}>
                      <button className="link" onClick={() => downloadFile(`/tickets/${t.id}/attachments/${a.id}`)}>{a.original_name || `file ${a.id}`}</button>
                      <div className="muted small">{a.kind} · {a.visibility} · {fmtDate(a.created_at)}</div>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {t.feedback.length > 0 && (
            <div className="card">
              <div className="card-head"><h2><Star size={19} color="var(--gold-600)" /> Resident feedback</h2></div>
              <ul className="plain">
                {t.feedback.map((f) => (
                  <li key={f.id}><strong>{'★'.repeat(f.rating)}<span className="muted">{'★'.repeat(5 - f.rating)}</span></strong>
                    <span className="muted small"> · via {f.channel} · {fmtDate(f.created_at)}</span>
                    {f.comment && <div>{f.comment}</div>}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="card">
            <div className="card-head"><h2><History size={19} color="var(--green-600)" /> History</h2></div>
            <ol className="timeline">
              {[...history].reverse().map((e) => (
                <li key={e.id}>
                  <strong style={{ textTransform: 'capitalize' }}>{e.event_type.replaceAll('_', ' ')}</strong>
                  {e.to_status && <> → {STATUS_LABELS[e.to_status]}</>}
                  {e.reason_label && <span className="badge">{e.reason_label}</span>}
                  <br /><span>{fmtDate(e.created_at)}{e.actor_name && ` · ${e.actor_name}`}</span>
                  {e.note && <div className="note">{e.note}{e.internal && e.event_type === 'note' && <span className="badge">internal</span>}</div>}
                </li>
              ))}
            </ol>
          </div>
        </div>

        <div>
          <div className="card subform-card">
            <div className="card-head"><h2><Zap size={19} color="var(--gold-600)" /> Actions</h2></div>
            {readOnly && <p className="muted">Oversight access is read-only.</p>}
            {isCoord && ['new', 'needs_review', 'reopened', 'waiting_info', 'assigned'].includes(t.status) && (
              <AssignForm ticket={t} run={run} />
            )}
            {t.allowed_transitions.length > 0 && <TransitionForm ticket={t} run={run} />}
            {canVerify && <VerifyForm ticket={t} run={run} />}
            {!readOnly && <UploadForm ticket={t} run={run} />}
            {!readOnly && <NoteForm ticket={t} run={run} />}
          </div>
          {isCoord && <PriorityForm ticket={t} run={run} />}
          {isCoord && ['new', 'needs_review', 'reopened', 'waiting_info'].includes(t.status) && <ReferPrivateForm ticket={t} run={run} />}
          {(t.resolution_track === 'B' || t.microfix) && <MicroFix ticket={t} run={run} />}
        </div>
      </div>
    </section>
  )
}

const STAGE_MISSED = { accept: 'Not accepted in time', first_action: 'No first action in time', hold: 'Hold update overdue' }

function Clock({ label, due, done, doneLabel, missed }) {
  if (!due && !done) return null
  const late = missed && !done
  const lateDone = due && done && new Date(done) > new Date(due)
  return (
    <>
      <dt>{label}</dt>
      <dd>
        {done ? <><CheckCircle2 size={14} color="var(--green-600)" style={{ verticalAlign: '-2px' }} /> {doneLabel} {fmtDate(done)}
          {lateDone && <span className="badge warn">late</span>}</>
          : <span className={late ? 'sla sla-overdue' : ''}>by {fmtDate(due)}{late && ' · missed'}</span>}
      </dd>
    </>
  )
}

function PartnerCard({ ticket: t, run, canEditRef }) {
  const [ref, setRef] = useState(t.partner_reference || '')
  const snap = t.route_snapshot
  const save = (e) => {
    e.preventDefault()
    run(() => api(`/tickets/${t.id}/partner-reference`, { method: 'PUT', body: { partner_reference: ref || null } }),
      'Partner reference saved.')
  }
  return (
    <div className="card">
      <div className="card-head"><h2><Building size={19} color="var(--green-600)" /> Partner: {t.assigned_organization_name}</h2></div>
      {t.stage_alerts.length > 0 && (
        <p className="row wrap" style={{ gap: '.4rem', margin: '0 0 .5rem' }}>
          {t.stage_alerts.map((a) => <span key={a} className="badge warn"><AlertTriangle size={12} /> {STAGE_MISSED[a] || a}</span>)}
        </p>
      )}
      <dl>
        <Clock label="Accept or decline" due={t.accept_due_at} done={t.accepted_at} doneLabel="Accepted"
          missed={t.stage_alerts.includes('accept')} />
        <Clock label="First action" due={t.first_action_due_at} done={t.first_action_at} doneLabel="Started"
          missed={t.stage_alerts.includes('first_action')} />
        {t.status === 'waiting_info' && (
          <><dt>On hold</dt><dd>{t.hold_reason_label || 'On hold'}{t.next_update_at && <> · next update by {fmtDate(t.next_update_at)}</>}</dd></>
        )}
        {t.asset_class && <><dt>Kind of asset</dt><dd>{t.asset_class}</dd></>}
        {snap && (
          <><dt>Routed by</dt><dd>{snap.rule_id ? <>Routing directory{snap.approval_reference && ` (${snap.approval_reference})`}</> : 'No directory rule'}
            {!snap.followed_directory && <span className="badge warn">different from directory</span>}</dd></>
        )}
        <dt>Partner reference</dt>
        <dd>{canEditRef ? (
          <form onSubmit={save} className="row" style={{ margin: 0 }}>
            <input value={ref} onChange={(e) => setRef(e.target.value)} maxLength={100} placeholder="Their work-order number"
              aria-label="Partner reference" style={{ maxWidth: 220 }} />
            <button className="secondary small" disabled={ref === (t.partner_reference || '')}>Save</button>
          </form>
        ) : (t.partner_reference || <span className="muted">—</span>)}</dd>
      </dl>
    </div>
  )
}

function ReportRow({ ticket, report: r, canReveal }) {
  const [contact, setContact] = useState(null)
  const [err, setErr] = useState('')
  const reveal = async () => {
    try {
      setContact((await api(`/tickets/${ticket.id}/reports/${r.id}/contact`)).contact)
    } catch (e) {
      setErr(e.message)
    }
  }
  return (
    <li>
      <strong>#{r.id}</strong> {r.attached_as_confirmation && <span className="badge">confirmation</span>}
      <span className="muted small"> {r.source_channel} · {fmtDate(r.created_at)}{r.submitted_by_user_id && ' · via steward'} · consent: {r.consent_status}</span>
      <div>{r.description}</div>
      {r.original_description && (
        <div className="small muted" translate="no">
          Original ({r.language}, translated automatically above): {r.original_description}
        </div>
      )}
      {r.location_text && <div className="small muted">{r.location_text}</div>}
      {r.has_contact && canReveal && (contact
        ? <div className="small">Contact: {contact} <span className="muted">(access logged)</span></div>
        : <button className="link small" onClick={reveal}>Show contact (logged)</button>)}
      {err && <span className="error small">{err}</span>}
    </li>
  )
}

function AssignForm({ ticket, run }) {
  const [orgs, setOrgs] = useState([])
  const [org, setOrg] = useState(ticket.assigned_organization_id ? String(ticket.assigned_organization_id) : '')
  const [trackChoice, setTrack] = useState(null)
  const [hours, setHours] = useState('')
  const [note, setNote] = useState('')
  const [asset, setAsset] = useState(ticket.asset_class || '')
  const [route, setRoute] = useState(null)
  const [test, setTest] = useState(false)
  useEffect(() => {
    api('/config/organizations').then((list) => setOrgs(list.filter((x) => x.type !== 'coordination')))
  }, [])
  // Ask the routing directory who should get this ticket, for the kind of asset chosen.
  useEffect(() => {
    api(`/tickets/${ticket.id}/routing${asset ? `?asset_class=${encodeURIComponent(asset)}` : ''}`).then((r) => {
      setRoute(r)
      if (r.suggested_organization_id && ticket.status !== 'assigned') setOrg(String(r.suggested_organization_id))
    }).catch(() => setRoute(null))
  }, [ticket.id, ticket.status, asset])
  const chosen = orgs.find((x) => String(x.id) === org)
  // Zone teams take community micro-fixes (Track B) when the category allows it; anyone can change it.
  const track = trackChoice ?? (chosen?.type === 'zone_team' && ticket.category.community_resolvable ? 'B' : 'A')
  const suggestedId = route?.suggested_organization_id
  const againstDirectory = route?.source === 'directory' && chosen && chosen.id !== suggestedId
  const notReady = chosen && !chosen.ready
  const submit = (e) => {
    e.preventDefault()
    run(() => api(`/tickets/${ticket.id}/assign`, {
      method: 'POST',
      body: {
        organization_id: Number(org), resolution_track: track, sla_hours: hours ? Number(hours) : null, note: note || null,
        asset_class: asset || null, test_assignment: notReady ? test : false,
      },
    }), 'Ticket assigned. The partner clocks have started.')
  }
  return (
    <form onSubmit={submit} className="subform">
      <h3>{ticket.status === 'assigned' ? 'Reassign' : 'Assign'}</h3>
      {route?.asset_classes?.length > 0 && (
        <label>Kind of asset
          <select value={asset} onChange={(e) => setAsset(e.target.value)}>
            <option value="">Not sure / any</option>
            {route.asset_classes.map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
        </label>
      )}
      <label>Send to
        <select value={org} onChange={(e) => { setOrg(e.target.value); setTrack(null) }} required>
          <option value="">Choose responsible organization</option>
          {orgs.map((o) => (
            <option key={o.id} value={o.id}>{o.name}{o.id === suggestedId ? ' (suggested)' : ''}{o.ready ? '' : ' (not ready yet)'}</option>
          ))}
        </select>
      </label>
      {route?.source === 'directory' && (
        <p className="small muted">Routing directory: {route.rule.organization}
          {route.rule.asset_class ? ` for ${route.rule.asset_class}` : ''}{route.rule.zone_specific ? ' in this area' : ' (all areas)'}
          {route.rule.approval_reference ? ` · ${route.rule.approval_reference}` : ''}</p>
      )}
      {route?.source === 'category' && <p className="small muted">No routing rule yet: suggested the usual responder for {ticket.category.name}.</p>}
      {againstDirectory && <p className="small warn-text" role="status">This is not the organization in the routing directory. Add a note saying why.</p>}
      {notReady && (
        <label className="inline">
          <input type="checkbox" checked={test} onChange={(e) => setTest(e.target.checked)} />
          Send as a test ticket: {chosen.name} has not finished its readiness checklist
        </label>
      )}
      <div className="row">
        <select value={track} onChange={(e) => setTrack(e.target.value)} aria-label="Track">
          <option value="A">Track A – institutional</option>
          <option value="B" disabled={!ticket.category.community_resolvable}>Track B – community micro-fix</option>
        </select>
        <input type="number" min="1" value={hours} onChange={(e) => setHours(e.target.value)} placeholder="Repair target hours (default)" aria-label="Repair target hours" />
      </div>
      <input value={note} onChange={(e) => setNote(e.target.value)} required={againstDirectory}
        placeholder={againstDirectory ? 'Why a different organization? (required)' : 'Note (optional)'} aria-label="Note" />
      <button className="primary" disabled={notReady && !test}>Assign</button>
    </form>
  )
}

const inDays = (n) => {
  const d = new Date(Date.now() + n * 864e5)
  return d.toISOString().slice(0, 10)
}

function TransitionForm({ ticket, run }) {
  const [to, setTo] = useState('')
  const [note, setNote] = useState('')
  const [reason, setReason] = useState('')
  const [nextUpdate, setNextUpdate] = useState(inDays(3))
  const reasons = ticket.reason_options?.[to]
  const submit = (e) => {
    e.preventDefault()
    const body = { to_status: to, note: note || null, reason_code: reasons ? reason : null }
    // End of the chosen day, so "update by Friday" means by Friday evening.
    if (to === 'waiting_info' && nextUpdate) body.next_update_at = new Date(`${nextUpdate}T23:59:00`).toISOString()
    run(() => api(`/tickets/${ticket.id}/transition`, { method: 'POST', body }),
      `Status changed to ${STATUS_LABELS[to]}.`).then((ok) => ok && (setTo(''), setNote(''), setReason('')))
  }
  return (
    <form onSubmit={submit} className="subform">
      <h3>Update status</h3>
      <div className="row wrap">
        {ticket.allowed_transitions.map((s) => (
          <button type="button" key={s} className={to === s ? 'primary small' : 'secondary small'} onClick={() => { setTo(s); setReason('') }}>
            {ticket.status === 'assigned' && s === 'needs_review' ? 'Decline (wrong team)' : TRANSITION_LABELS[s] || STATUS_LABELS[s]}
          </button>
        ))}
      </div>
      {to && (
        <>
          {reasons && (
            <label>Reason
              <select value={reason} onChange={(e) => setReason(e.target.value)} required>
                <option value="">Choose a reason</option>
                {Object.entries(reasons).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
              </select>
            </label>
          )}
          {to === 'waiting_info' && (
            <label>Next update by
              <input type="date" value={nextUpdate} min={inDays(0)} onChange={(e) => setNextUpdate(e.target.value)} required />
              <span className="small muted">The coordinator is alerted if the ticket is still on hold after this date.</span>
            </label>
          )}
          <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Action note (required for most changes)" />
          {to === 'resolved_pending_verification' && <p className="small muted">Upload evidence first (below).</p>}
          <button className="primary">Confirm: {STATUS_LABELS[to]}</button>
        </>
      )}
    </form>
  )
}

function ReferPrivateForm({ ticket, run }) {
  const [note, setNote] = useState('')
  const [open, setOpen] = useState(false)
  const submit = (e) => {
    e.preventDefault()
    run(() => api(`/tickets/${ticket.id}/refer-private`, { method: 'POST', body: { note } }),
      'Closed as private property. The resident was sent a Hire a fixer link.').then((ok) => ok && setNote(''))
  }
  return (
    <div className="card subform">
      <h3>Inside a home or compound?</h3>
      <p className="small muted">If the fault is on private property, close this report and send the resident a ready-made
        Hire a fixer link, so it still gets fixed.</p>
      {!open ? <button className="secondary small" onClick={() => setOpen(true)}>Private property: send to Hire a fixer</button> : (
        <form onSubmit={submit}>
          <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} minLength={3} maxLength={500} required
            placeholder="Why it is private, e.g. the leak is on the pipe inside the compound (sent to the resident)" />
          <button className="primary small" disabled={note.trim().length < 3}>Close and send the link</button>
        </form>
      )}
    </div>
  )
}

function VerifyForm({ ticket, run }) {
  const [note, setNote] = useState('')
  const decide = (decision, msg) => run(() => api(`/tickets/${ticket.id}/verify-closure`, { method: 'POST', body: { decision, note } }), msg)
  return (
    <div className="subform">
      <h3>Verify closure</h3>
      <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="What did you check? (required)" />
      <div className="row wrap">
        <button className="primary small" disabled={!note} onClick={() => decide('accept', 'Closure verified; resident notified.')}>Accept &amp; close</button>
        <button className="secondary small" disabled={!note} onClick={() => decide('more_evidence', 'More evidence requested.')}>Need more evidence</button>
        <button className="danger small" disabled={!note} onClick={() => decide('reopen', 'Ticket reopened.')}>Not fixed – reopen</button>
      </div>
    </div>
  )
}

function UploadForm({ ticket, run }) {
  const [file, setFile] = useState(null)
  const [kind, setKind] = useState('evidence')
  const submit = (e) => {
    e.preventDefault()
    const form = new FormData()
    form.append('file', file)
    form.append('kind', kind)
    run(() => api(`/tickets/${ticket.id}/attachments`, { method: 'POST', form }), 'File uploaded.').then((ok) => ok && setFile(null))
  }
  return (
    <form onSubmit={submit} className="subform">
      <h3>Upload photo / evidence</h3>
      <div className="row">
        <select value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Kind">
          <option value="evidence">Completion evidence</option>
          <option value="photo">Photo</option>
          <option value="document">Document</option>
        </select>
        <input type="file" accept="image/jpeg,image/png,image/webp,application/pdf" onChange={(e) => setFile(e.target.files[0] || null)} required />
      </div>
      <button className="secondary" disabled={!file}>Upload</button>
    </form>
  )
}

function NoteForm({ ticket, run }) {
  const [note, setNote] = useState('')
  const submit = (e) => {
    e.preventDefault()
    run(() => api(`/tickets/${ticket.id}/notes`, { method: 'POST', body: { note, internal: true } }), 'Internal note added.')
      .then((ok) => ok && setNote(''))
  }
  return (
    <form onSubmit={submit} className="subform">
      <h3>Internal note</h3>
      <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} required placeholder="Not visible to residents" />
      <button className="secondary">Add note</button>
    </form>
  )
}

function Duplicates({ ticket, run }) {
  const [cands, setCands] = useState(null)
  useEffect(() => { api(`/triage/duplicates?ticket_id=${ticket.id}`).then(setCands) }, [ticket.id])
  if (!cands) return null
  return (
    <div className="card warnbox">
      <h2>Possible duplicates</h2>
      {!cands.length && <p className="muted">No active candidates remain.</p>}
      <ul className="plain">
        {cands.map((c) => (
          <li key={c.ticket_id}>
            <Link to={`/staff/tickets/${c.ticket_id}`}>{c.tracking_id}</Link> · {STATUS_LABELS[c.status]} · <span className="small">{c.reason}</span>
            <div className="small">{c.description}</div>
            <button className="secondary small" onClick={() => run(() => api('/triage/merge', {
              method: 'POST', body: { source_ticket_id: ticket.id, target_ticket_id: c.ticket_id },
            }), `Merged into ${c.tracking_id}.`)}>Merge this ticket into {c.tracking_id}</button>
          </li>
        ))}
      </ul>
      <button className="secondary small" onClick={() => run(() => api(`/triage/${ticket.id}/not-duplicate`, { method: 'POST' }), 'Marked as not a duplicate.')}>
        Not a duplicate — keep separate
      </button>
    </div>
  )
}

function PriorityForm({ ticket, run }) {
  const [severity, setSeverity] = useState(ticket.severity)
  const [context, setContext] = useState(ticket.context_score)
  const [override, setOverride] = useState('')
  const [reason, setReason] = useState('')
  const submit = (e) => {
    e.preventDefault()
    run(() => api(`/tickets/${ticket.id}/priority`, {
      method: 'PATCH',
      body: {
        severity: Number(severity), context_score: Number(context),
        override_score: override !== '' ? Number(override) : null, reason: reason || null,
      },
    }), 'Priority updated.')
  }
  return (
    <details className="card">
      <summary><strong>Priority inputs</strong> <span className="muted small">{ticket.priority_reason}</span></summary>
      <form onSubmit={submit} className="subform">
        <div className="row wrap">
          <label>Severity (1–5)<input type="number" min="1" max="5" value={severity} onChange={(e) => setSeverity(e.target.value)} /></label>
          <label>Context (0–5)<input type="number" min="0" max="5" step="0.5" value={context} onChange={(e) => setContext(e.target.value)} /></label>
          <label>Override score<input type="number" step="0.1" value={override} onChange={(e) => setOverride(e.target.value)} placeholder="optional" /></label>
        </div>
        <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason (required for override)" />
        <div className="row">
          <button className="secondary">Save priority</button>
          {ticket.priority_overridden && (
            <button type="button" className="link" onClick={() => run(() => api(`/tickets/${ticket.id}/priority`, { method: 'PATCH', body: { clear_override: true } }), 'Override cleared.')}>Clear override</button>
          )}
        </div>
      </form>
    </details>
  )
}

const MF_NEXT = { proposed: ['approved'], approved: ['in_progress'], in_progress: ['submitted'], submitted: ['verified', 'in_progress'], verified: ['closed'] }

function MicroFix({ ticket, run }) {
  const mf = ticket.microfix
  const { hasRole } = useAuth()
  const [orgs, setOrgs] = useState([])
  const [f, setF] = useState({ owner_team_id: '', budget_cap: '', funding_source: 'repair_fund', verification_requirements: 'Before and after photos; verifier site visit' })
  const [cost, setCost] = useState('')
  useEffect(() => { api('/config/organizations').then((o) => setOrgs(o.filter((x) => x.type === 'zone_team'))) }, [])

  if (!mf) {
    if (!hasRole('coordinator')) return null
    return (
      <form className="card" onSubmit={(e) => {
        e.preventDefault()
        run(() => api(`/tickets/${ticket.id}/microfix`, { method: 'POST', body: { ...f, owner_team_id: Number(f.owner_team_id), budget_cap: Number(f.budget_cap) } }), 'Micro-fix project created.')
      }}>
        <h2>Create community micro-fix (Track B)</h2>
        <div className="row wrap">
          <select required value={f.owner_team_id} onChange={(e) => setF({ ...f, owner_team_id: e.target.value })} aria-label="Zone team">
            <option value="">Zone team</option>
            {orgs.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
          </select>
          <input required type="number" min="1" placeholder="Budget cap" value={f.budget_cap} onChange={(e) => setF({ ...f, budget_cap: e.target.value })} />
          <select value={f.funding_source} onChange={(e) => setF({ ...f, funding_source: e.target.value })} aria-label="Funding source">
            <option value="volunteer">Volunteer labour</option><option value="repair_fund">Repair fund</option>
            <option value="donation">Donation</option><option value="sponsor">Sponsor</option>
          </select>
        </div>
        <input required value={f.verification_requirements} onChange={(e) => setF({ ...f, verification_requirements: e.target.value })} />
        <button className="secondary">Create project</button>
      </form>
    )
  }
  return (
    <div className="card">
      <h2>Micro-fix project</h2>
      <p>Status: <strong>{mf.status}</strong> · Budget cap {mf.budget_cap} ({mf.funding_source}) · Actual cost {mf.actual_cost ?? '—'} ·
        Funds {mf.funds_released ? <strong>released</strong> : 'held until verification'}</p>
      <p className="small muted">Verification: {mf.verification_requirements}</p>
      <div className="row wrap">
        {(MF_NEXT[mf.status] || []).map((s) => (
          <button key={s} className="secondary small" onClick={() => run(() => api(`/tickets/${ticket.id}/microfix/transition`, {
            method: 'POST', body: { to_status: s, actual_cost: s === 'submitted' ? Number(cost) : null },
          }), `Micro-fix moved to ${s}.`)} disabled={s === 'submitted' && cost === ''}>→ {s}</button>
        ))}
        {mf.status === 'in_progress' && <input type="number" min="0" placeholder="Actual cost" value={cost} onChange={(e) => setCost(e.target.value)} />}
      </div>
    </div>
  )
}
