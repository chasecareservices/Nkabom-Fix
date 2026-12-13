export const STATUS_LABELS = {
  new: 'New',
  needs_review: 'Needs review',
  assigned: 'Assigned',
  accepted: 'Accepted',
  in_progress: 'In progress',
  waiting_info: 'Waiting for information',
  resolved_pending_verification: 'Resolved – pending verification',
  closed: 'Closed',
  reopened: 'Reopened',
  rejected: 'Rejected',
}

export const SLA_LABELS = {
  none: '—',
  on_track: 'On track',
  due_soon: 'Due soon',
  overdue: 'Overdue',
  met: 'Met',
  missed: 'Missed',
}

export const TRANSITION_LABELS = {
  needs_review: 'Send back for review',
  rejected: 'Reject',
  accepted: 'Accept',
  in_progress: 'Start / resume work',
  waiting_info: 'Request information',
  resolved_pending_verification: 'Mark resolved',
  reopened: 'Reopen',
}

export const ROLE_HOME = {
  coordinator: '/staff/queue',
  admin: '/staff/queue',
  verifier: '/staff/queue?status=resolved_pending_verification',
  responder: '/staff/queue?mine=1',
  steward: '/staff/steward',
  oversight: '/staff/dashboard',
  fixer: '/fixer/jobs',
}

export const fmtDate = (iso) => (iso ? new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : '—')

export function dueText(iso) {
  if (!iso) return ''
  const ms = new Date(iso) - Date.now()
  const h = Math.round(Math.abs(ms) / 36e5)
  const span = h >= 48 ? `${Math.round(h / 24)} days` : `${h} h`
  return ms >= 0 ? `due in ${span}` : `${span} overdue`
}

export const JOB_STATUS = {
  open: ['Getting prices', 'new'],
  assigned: ['Fixer chosen', 'assigned'],
  in_progress: ['Being worked on', 'in_progress'],
  done: ['Waiting for customer OK', 'resolved_pending_verification'],
  completed: ['Completed', 'closed'],
  disputed: ['Problem reported', 'disputed'],
  cancelled: ['Cancelled', 'rejected'],
}

export const cedis = (n) => (n == null ? '—' : `GH₵${Number(n).toLocaleString(undefined, { maximumFractionDigits: 2 })}`)
