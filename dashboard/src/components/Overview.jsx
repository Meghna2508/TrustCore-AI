import React, { useState } from 'react'
import { api } from '../api.js'
import { DECISION_CLASS, RISK_CLASS, score, timeAgo } from '../format.js'
import { useLoad } from '../hooks.js'
import { Card, Chip, State } from './ui.jsx'

const Stat = ({ label, value, href }) => {
  const body = (<><div className="mut">{label}</div><div className="big">{value}</div></>)
  return href ? <a className="card stat" href={href}>{body}</a> : <div className="card stat">{body}</div>
}

export default function Overview() {
  const q = useLoad(() => Promise.all([api.summary(), api.scenarios(), api.decisions(5)]), [])
  const [running, setRunning] = useState(null)
  const [error, setError] = useState(null)

  async function run(name) {
    setRunning(name)
    setError(null)
    try {
      await api.runScenario(name)
      const [latest] = await api.decisions(1)
      location.hash = `#/decisions/${latest.id}`
    } catch (e) {
      setError(e)
      setRunning(null)
    }
  }

  return (
    <State {...q}>
      {([summary, scenarios, recent]) => (
        <>
          <h1>Overview</h1>
          <div className="grid4">
            <Stat label="Runs" value={summary.total_runs} />
            <Stat label="Answered" value={summary.by_decision.ANSWER} />
            <Stat label="Waiting for a human" value={summary.escalations.PENDING} href="#/escalations" />
            <Stat label="Changed decisions" value={summary.changed_decisions} />
          </div>
          {error && <div className="notice bad" role="alert">{error.message}</div>}
          <div className="grid2">
            <Card title="Run a scenario">
              <div className="scroll">
                <table>
                  <thead><tr><th>Scenario</th><th>Domain</th><th>Expected</th><th /></tr></thead>
                  <tbody>
                    {scenarios.map((s) => (
                      <tr key={s.name}>
                        <td><b>{s.name}</b><div className="mut small">{s.query}</div></td>
                        <td className="mut">{s.domain}</td>
                        <td><Chip cls={DECISION_CLASS[s.expected_decision]}>{s.expected_decision}</Chip></td>
                        <td className="right">
                          <button className="btn" disabled={running !== null} onClick={() => run(s.name)}>
                            {running === s.name ? 'Running...' : 'Run'}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
            <Card title="Recent decisions">
              {recent.length === 0 && <p className="mut">Nothing yet. Run a scenario.</p>}
              <div className="stack">
                {recent.map((d) => (
                  <a key={d.id} className="item" href={`#/decisions/${d.id}`}>
                    <Chip cls={DECISION_CLASS[d.decision]}>{d.decision}</Chip>
                    <div><b>{d.incident_id}</b> <span className="mut">
                      Risk {d.risk_level}, confidence {score(d.confidence_score)} · {timeAgo(d.created_at)}
                    </span></div>
                  </a>
                ))}
              </div>
              <p><a href="#/decisions">View all decisions</a></p>
            </Card>
          </div>
          <Card title="Decisions by type">
            <div className="grid3">
              {Object.entries(summary.by_decision).map(([k, n]) => (
                <div key={k} className="item"><Chip cls={DECISION_CLASS[k]}>{k}</Chip><b>{n}</b></div>
              ))}
            </div>
            <div className="row">
              {Object.entries(summary.by_risk).map(([k, n]) => (
                <span key={k} className="mut">Risk <Chip cls={RISK_CLASS[k]}>{k}</Chip> <b>{n}</b></span>
              ))}
            </div>
          </Card>
        </>
      )}
    </State>
  )
}
