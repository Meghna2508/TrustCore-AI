import React from 'react'
import { api } from '../api.js'
import { DECISION_CLASS, RISK_CLASS, TRUST_CLASS, parseFinding, score, timeAgo } from '../format.js'
import { useLoad } from '../hooks.js'
import { Radar } from './charts.jsx'
import { Card, Chip, State } from './ui.jsx'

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
        const p = row.payload, c = p.confidence, v = p.verification
        const text = (cid) => p.claims.find((x) => x.claim_id === cid)?.text ?? cid
        const findings = c ? c.adversarial_findings.map(parseFinding) : []
        const escalated = row.decision === 'HUMAN_ESCALATION'
        const signals = c ? [
          ['Confidence score', score(c.confidence_score)], ['Dependency penalty', score(c.dependency_penalty)],
          ['Security findings', findings.length], ['Unsupported claims', v.unsupported_claims.length],
          ['Contradictions', v.contradictions.length], ['Source reliability', score(v.source_reliability)],
        ] : []
        return (
          <>
            <a href="#/decisions">Back to decisions</a>
            <div className="titlerow">
              <h1>{row.incident_id}</h1>
              <Chip cls={DECISION_CLASS[row.decision]}>{row.decision}</Chip>
              <Chip cls={RISK_CLASS[row.risk_level]}>Risk {row.risk_level}</Chip>
            </div>
            {p.proposed_action && <p className="mut">Proposed action: <b>{p.proposed_action}</b></p>}
            {escalated && (
              <div className="banner" role="note">
                <b>Escalated to a human.</b> No action may be taken until a person authorizes it.
                {c && c.confidence_score >= 0.8 && <> High confidence ({score(c.confidence_score)}) did not authorize it: confidence alone never approves a high-impact decision.</>}
              </div>
            )}
            {p.engine_error && <div className="notice bad" role="alert">Confidence engine failed, so the system fell back to a human: {p.engine_error}</div>}

            <div className="grid3">
              <Card title="Confidence intelligence">
                {c ? (
                  <>
                    <div className="scorerow"><span className="huge">{score(c.confidence_score)}</span>
                      <span className="mut small">raw {score(c.raw_confidence_score)} minus penalty {score(c.dependency_penalty)}</span></div>
                    <Radar values={c.confidence_dimensions} />
                  </>
                ) : <p className="mut">No usable confidence result.</p>}
              </Card>
              <Card title="Trust monitoring">
                {c ? <Chip cls={TRUST_CLASS[c.trust_status]}>{c.trust_status}</Chip> : <p className="mut">Unavailable</p>}
                <h3>Signals behind this status</h3>
                <p className="mut small">The engine does not state a reason, so these are the inputs we have.</p>
                <dl className="status">{signals.map(([k, val]) => <React.Fragment key={k}><dt>{k}</dt><dd>{val}</dd></React.Fragment>)}</dl>
                <h3>Trust across revisions</h3>
                <ol className="timeline">
                  {history.map((h, i) => {
                    const prev = history[i - 1]
                    const changed = prev && prev.trust_status !== h.trust_status
                    return (
                      <li key={h.id} aria-current={h.id === row.id ? 'true' : undefined}>
                        <a href={`#/decisions/${h.id}`}>Revision {h.revision}</a>{' '}
                        {h.trust_status ? <Chip cls={TRUST_CLASS[h.trust_status]}>{h.trust_status}</Chip> : <span className="mut">unavailable</span>}
                        {changed && <span className="badge">was {prev.trust_status || 'unavailable'}</span>}
                      </li>
                    )
                  })}
                </ol>
              </Card>
              <Card title="Risk">
                <Chip cls={RISK_CLASS[p.risk.level]}>{p.risk.level}</Chip>
                <List items={p.risk.reasons} empty="No risk factors flagged." />
                <p>Reversible: <b>{p.risk.reversible ? 'yes' : 'no'}</b></p>
                <p>Human authorization: <b>{p.risk.requires_human_authorization ? 'required' : 'not required'}</b></p>
              </Card>
            </div>

            <div className="grid2eq">
              <Card title="Security findings">
                {findings.length === 0 ? (
                  <p className="mut">No manipulation language detected in the request or claims.</p>
                ) : (
                  <div className="stack">
                    {findings.map((f, i) => (
                      <div key={i} className="finding">
                        <Chip cls="esc">{f.label}</Chip> <span className="mut small">found in {f.where || 'unknown'}</span>
                        {f.explain && <div className="small">{f.explain}</div>}
                      </div>
                    ))}
                  </div>
                )}
                <p className="mut small">Phrase-based check on the request and claims. It is a heuristic, not a guarantee.</p>
              </Card>
              <Card title="Verification risks">
                <p className="mut small">Evidence problems, kept separate from security findings.</p>
                <p>Source reliability: <b>{score(v.source_reliability)}</b></p>
                <h3>Supported ({v.supported_claims.length})</h3><List items={v.supported_claims.map(text)} empty="None" />
                <h3>Unsupported ({v.unsupported_claims.length})</h3><List items={v.unsupported_claims.map(text)} empty="None" />
                <h3>Contradictions ({v.contradictions.length})</h3><List items={v.contradictions} empty="None" />
                <h3>Missing evidence ({v.missing_evidence.length})</h3><List items={v.missing_evidence} empty="None" />
              </Card>
            </div>

            <div className="grid2">
              <Card title="Why this decision">
                <List items={p.decision.reasons} empty="No reasons recorded." />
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
