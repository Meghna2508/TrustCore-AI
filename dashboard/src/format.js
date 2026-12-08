export const DECISION_CLASS = {
  ANSWER: 'ans', VERIFY: 'ver', CLARIFY: 'cla',
  SPECIALIST_REVIEW: 'spe', HUMAN_ESCALATION: 'esc', REASSESS: 'rea',
}
export const RISK_CLASS = { LOW: 'ans', MEDIUM: 'ver', HIGH: 'esc', CRITICAL: 'esc' }
export const TRUST_CLASS = { TRUSTED: 'ans', PROVISIONAL: 'ver', UNTRUSTED: 'esc' }
export const OUTCOME_CLASS = { APPROVED: 'ans', REJECTED: 'esc', PENDING: 'ver' }

export const score = (v) => (v == null ? 'n/a' : Number(v).toFixed(2))

export function timeAgo(iso) {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000)
  if (s < 60) return 'just now'
  const m = Math.floor(s / 60)
  if (m < 60) return `${m} min ago`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h} h ago`
  return `${Math.floor(h / 24)} d ago`
}
