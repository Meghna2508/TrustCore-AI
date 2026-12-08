import React from 'react'
import { api } from '../api.js'
import { DECISION_CLASS, RISK_CLASS, TRUST_CLASS, score, timeAgo } from '../format.js'
import { useLoad } from '../hooks.js'
import { Bar, Card, Chip, State } from './ui.jsx'

const List = ({ items, empty }) =>
  items.length ? <ul>{items.map((t, i) => <li key={i}>{t}</li>)}</ul> : <p className="mut">{empty}</p>

export default function DecisionDetail({ id }) {
  const q = useLoad(async () => {
    const row = await api.decision(id)
    const history = await api.history(row.incident_id)
    return { row, history }
  }, [id])

  return (
    <State {...q}>
      {({ row, history }) => {
        const p = row.payload
        const c = p.confidence
        const v = p.verification
        const text = (cid) => p.claims.find((x) => x.claim_id === cid)?.text ?? cid
        const highConfidenceEscalation = p.decision.decision === 'HUMAN_ESCALATION' && c && c.confidence_score >= 0.8
        return (
          <>
            <a href="#/decisions">Back to decisions</a>
            <div className="titlerow">
              <h1>{row.incident_id}</h1>
              <Chip cls={DECISION_CLASS[row.decision]}>{row.decision}</Chip>
              <Chip cls={RISK_CLASS[row.risk_level]}>Risk {row.risk_level}</Chip>
            </div>
            {p.proposed_action && <p className="mut">Proposed action: <b>{p.proposed_action}</b></p>}
            {p.engine_error && (
              <div className="notice bad" role="alert">
                Confidence engine failed, so the system fell back to a human: {p.engine_error}
              </div>
            )}
            <div className="grid3">
              <Card title="Confidence">
                {c ? (
                  <>
                    <div className="huge">{score(c.confidence_score)}</div>
                    <Chip cls={TRUST_CLASS[c.trust_status]}>{c.trust_status}</Chip>
                    <p className="mut small">Raw {score(c.raw_confidence_score)} minus penalty {score(c.dependency_penalty)}</p>
                    {Object.entries(c.confidence_dimensions).map(([k, val]) => (
                      <Bar key={k} label={k[0].toUpperCase() + k.slice(1)} value={val} />
                    ))}
                    {c.adversarial_findings.length > 0 && (
                      <><h3>Adversarial findings</h3><List items={c.adversarial_findings} empty="" /></>
                    )}
                  </>
                ) : <p className="mut">No usable confidence result.</p>}
              </Card>
              <Card title="Risk">
                <Chip cls={RISK_CLASS[p.risk.level]}>{p.risk.level}</Chip>
                <List items={p.risk.reasons} empty="No risk factors flagged." />
                <p>Reversible: <b>{p.risk.reversible ? 'yes' : 'no'}</b></p>
                <p>Human authorization: <b>{p.risk.requires_human_authorization ? 'required' : 'not required'}</b></p>
              </Card>
              <Card title="Evidence check">
                <p>Source reliability: <b>{score(v.source_reliability)}</b></p>
                <h3>Supported ({v.supported_claims.length})</h3>
                <List items={v.supported_claims.map(text)} empty="None" />
                <h3>Unsupported ({v.unsupported_claims.length})</h3>
                <List items={v.unsupported_claims.map(text)} empty="None" />
                {v.contradictions.length > 0 && <><h3>Contradictions</h3><List items={v.contradictions} empty="" /></>}
                {v.missing_evidence.length > 0 && <><h3>Missing evidence</h3><List items={v.missing_evidence} empty="" /></>}
              </Card>
            </div>
            <div className="grid2">
              <Card title="Why this decision">
                <List items={p.decision.reasons} empty="No reasons recorded." />
                {highConfidenceEscalation && (
                  <div className="notice warn">
                    High confidence ({score(c.confidence_score)}) did not authorize the action. Confidence alone never approves a high-impact decision.
                  </div>
                )}
                <p className="mut">Routed to <b>{p.destination}</b>: {p.next_step}</p>
              </Card>
              <Card title="History">
                <ol className="timeline">
                  {history.map((h) => (
                    <li key={h.id} aria-current={h.id === row.id ? 'true' : undefined}>
                      <a href={`#/decisions/${h.id}`}>Revision {h.revision}</a>{' '}
                      <Chip cls={DECISION_CLASS[h.decision]}>{h.decision}</Chip>
                      {h.changed && <span className="badge">changed</span>}
                      <div className="mut small">{timeAgo(h.created_at)}</div>
                    </li>
                  ))}
                </ol>
              </Card>
            </div>
          </>
        )
      }}
    </State>
  )
}
