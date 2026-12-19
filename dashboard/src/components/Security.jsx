import React from 'react'
import { api } from '../api.js'
import { DECISION_CLASS, parseFinding, timeAgo } from '../format.js'
import { useLoad } from '../hooks.js'
import { Card, Chip, State } from './ui.jsx'

export default function Security() {
  const q = useLoad(() => api.decisions(200), [])
  return (
    <State {...q}>
      {(rows) => {
        const flagged = rows.filter((d) => d.payload.confidence && d.payload.confidence.adversarial_findings.length > 0)
        const counts = {}
        flagged.forEach((d) => d.payload.confidence.adversarial_findings.map(parseFinding)
          .forEach((f) => { counts[f.label] = (counts[f.label] || 0) + 1 }))
        return (
          <>
            <h1>Security findings</h1>
            <p className="mut">Manipulation language detected by the confidence engine in the request or claims, among the latest {rows.length} runs. These are separate from evidence problems, which appear under each decision's verification risks.</p>
            <div className="grid4">
              <div className="card kpi"><div className="mut">Runs with findings</div><div className="big">{flagged.length}</div></div>
              {Object.entries(counts).map(([k, n]) => (
                <div key={k} className="card kpi crit"><div className="mut">{k}</div><div className="big">{n}</div></div>
              ))}
            </div>
            <Card title="Flagged runs">
              {flagged.length === 0 && <p className="mut">No findings so far. Run the <b>adversarial</b> scenario from the Overview to see one.</p>}
              {flagged.length > 0 && (
                <div className="scroll"><table>
                  <thead><tr><th>Incident</th><th>Findings</th><th>Decision</th><th>When</th></tr></thead>
                  <tbody>
                    {flagged.map((d) => (
                      <tr key={d.id} className="crit">
                        <td><a href={`#/decisions/${d.id}`}><b>{d.incident_id}</b></a></td>
                        <td>{d.payload.confidence.adversarial_findings.map(parseFinding).map((f, i) => (
                          <div key={i}><Chip cls="esc">{f.label}</Chip> <span className="mut small">in {f.where}</span>
                            <div className="small mut">{f.explain}</div></div>))}</td>
                        <td><Chip cls={DECISION_CLASS[d.decision]}>{d.decision}</Chip></td>
                        <td className="mut">{timeAgo(d.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table></div>
              )}
              <p className="mut small">Detection is a phrase-based heuristic on the request and claims. It does not inspect evidence and can miss rephrased attacks.</p>
            </Card>
          </>
        )
      }}
    </State>
  )
}
