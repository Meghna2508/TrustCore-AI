import React from 'react'
import { api } from '../api.js'
import { DECISION_CLASS, RISK_CLASS, TRUST_CLASS, score, timeAgo } from '../format.js'
import { useLoad } from '../hooks.js'
import { Card, Chip, State } from './ui.jsx'

export default function Decisions() {
  const q = useLoad(() => api.decisions(100), [])
  return (
    <State {...q}>
      {(rows) => (
        <>
          <h1>Decisions</h1>
          <Card>
            {rows.length === 0 && <p className="mut">No decisions recorded yet.</p>}
            <div className="scroll">
              <table>
                <thead><tr><th>#</th><th>Incident</th><th>Decision</th><th>Risk</th><th>Confidence</th><th>Trust</th><th>Rev.</th><th>When</th></tr></thead>
                <tbody>
                  {rows.map((d) => (
                    <tr key={d.id} className={d.decision === 'HUMAN_ESCALATION' ? 'crit' : ''}>
                      <td><a href={`#/decisions/${d.id}`}>{d.id}</a></td>
                      <td><b>{d.incident_id}</b></td>
                      <td><Chip cls={DECISION_CLASS[d.decision]}>{d.decision}</Chip>{d.changed && <span className="badge">changed</span>}</td>
                      <td><Chip cls={RISK_CLASS[d.risk_level]}>{d.risk_level}</Chip></td>
                      <td>{score(d.confidence_score)}</td>
                      <td>{d.trust_status ? <Chip cls={TRUST_CLASS[d.trust_status]}>{d.trust_status}</Chip> : <span className="mut">n/a</span>}</td>
                      <td>{d.revision}</td>
                      <td className="mut">{timeAgo(d.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </State>
  )
}
