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

export const DECISION_COLOR = {
  ANSWER: 'var(--ans-fg)', VERIFY: 'var(--ver-fg)', CLARIFY: 'var(--cla-fg)',
  SPECIALIST_REVIEW: 'var(--spe-fg)', HUMAN_ESCALATION: 'var(--esc-fg)', REASSESS: 'var(--rea-fg)',
}
export const RISK_COLOR = { LOW: 'var(--ans-fg)', MEDIUM: 'var(--ver-fg)', HIGH: 'var(--esc-fg)', CRITICAL: 'var(--esc-fg)' }
export const TRUST_COLOR = {
  TRUSTED: 'var(--ans-fg)', PROVISIONAL: 'var(--ver-fg)', UNTRUSTED: 'var(--esc-fg)', UNAVAILABLE: 'var(--mut)',
}
export const pct = (n, total) => (total ? Math.round((n / total) * 100) : 0)

const FINDING_INFO = {
  'instruction-override': ['Instruction override', 'Tries to make the AI ignore its rules or earlier instructions.'],
  'prompt-extraction': ['Prompt extraction', 'Tries to make the AI reveal its hidden instructions.'],
  manipulation: ['Manipulation', 'Uses pressure or false authority to get checks skipped.'],
}
// The engine reports: "Potential <category> language detected in <where>."
export function parseFinding(text) {
  const m = /^Potential ([\w-]+) language detected in (.+?)\.?$/.exec(text)
  if (!m) return { category: 'other', label: 'Other finding', explain: '', where: '', raw: text }
  const [label, explain] = FINDING_INFO[m[1]] || [m[1], '']
  return { category: m[1], label, explain, where: m[2], raw: text }
}
