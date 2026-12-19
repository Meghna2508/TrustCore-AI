import React, { useState } from 'react'
import { api } from '../api.js'
import { DECISION_CLASS, DECISION_COLOR, RISK_CLASS, pct, score, timeAgo } from '../format.js'
import { useLoad } from '../hooks.js'
import { Donut } from './charts.jsx'
import { Card, Chip, State } from './ui.jsx'

const Kpi = ({ label, value, sub, href, tone = '' }) => {
  const body = (<><div className="mut">{label}</div><div className="big">{value}</div><div className="mut small">{sub}</div></>)
  return href ? <a className={`card kpi ${tone}`} href={href}>{body}</a> : <div className={`card kpi ${tone}`}>{body}</div>
}

export default function Overview() {
  const q = useLoad(() => Promise.all([api.summary(), api.scenarios(), api.decisions(8)]), [])
  const [running, setRunning] = useState(null)
  const [error, setError] = useState(null)

  async function run(name) {
    setRunning(name); setError(null)
    try {
      await api.runScenario(name)
      const [latest] = await api.decisions(1)
      location.hash = `#/decisions/${latest.id}`
    } catch (e) { setError(e); setRunning(null) }
  }

  return (
    <State {...q}>
      {([s, scenarios, recent]) => {
        const pending = s.escalations.PENDING
        const donut = Object.entries(s.by_decision).map(([k, n]) => ({ key: k, label: k, count: n, color: DECISION_COLOR[k] }))
        return (
          <>
            <h1>Overview</h1>
            <div className="grid4">
              <Kpi label="Total decisions" value={s.total_runs} sub={`${s.incidents} incident${s.incidents === 1 ? '' : 's'}`} />
              <Kpi label="Trusted assessments" value={s.trust.TRUSTED} sub={`${pct(s.trust.TRUSTED, s.total_runs)}% of runs`} />
              <Kpi label="Pending escalations" value={pending} href="#/escalations" tone={pending > 0 ? 'crit' : ''}
                   sub={pending > 0 ? 'waiting for a human' : 'nothing waiting'} />
              <Kpi label="High-risk incidents" value={s.high_risk_incidents} sub="latest run is HIGH or CRITICAL" tone={s.high_risk_incidents > 0 ? 'warn' : ''} />
            </div>
            {error && <div className="notice bad" role="alert">{error.message}</div>}
            <div className="grid2eq">
              <Card title="Decision distribution">
                <Donut rows={donut} label="Decision distribution" />
              </Card>
              <Card title="System status">
                <dl className="status">
                  <dt>API</dt><dd><Chip cls="ans">Connected</Chip></dd>
                  <dt>Last run</dt><dd>{s.last_run_at ? timeAgo(s.last_run_at) : <span className="mut">No runs yet</span>}</dd>
                  <dt>Confidence engine</dt>
                  <dd>{s.engine_failures === 0 ? <Chip cls="ans">No failures</Chip>
                    : <Chip cls="esc">{s.engine_failures} failed run{s.engine_failures === 1 ? '' : 's'}</Chip>}</dd>
                  <dt>Longest wait</dt><dd>{s.oldest_pending_at ? timeAgo(s.oldest_pending_at) : <span className="mut">Nothing waiting</span>}</dd>
                  <dt>Security findings</dt>
                  <dd>{s.adversarial_runs === 0 ? <span className="mut">None</span> : <a href="#/security">{s.adversarial_runs} run{s.adversarial_runs === 1 ? '' : 's'}</a>}</dd>
                </dl>
              </Card>
            </div>
            <div className="grid2">
              <Card title="Run a scenario">
                <div className="scroll">
                  <table>
                    <thead><tr><th>Scenario</th><th>Domain</th><th>Expected</th><th /></tr></thead>
                    <tbody>
                      {scenarios.map((sc) => (
                        <tr key={sc.name}>
                          <td><b>{sc.name}</b><div className="mut small">{sc.query}</div></td>
                          <td className="mut">{sc.domain}</td>
                          <td><Chip cls={DECISION_CLASS[sc.expected_decision]}>{sc.expected_decision}</Chip></td>
                          <td className="right">
                            <button className="btn" disabled={running !== null} onClick={() => run(sc.name)}>
                              {running === sc.name ? 'Running...' : 'Run'}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
              <Card title="Recent activity">
                {recent.length === 0 && <p className="mut">Nothing yet. Run a scenario.</p>}
                <div className="stack">
                  {recent.map((d) => (
                    <a key={d.id} className={`item ${d.decision === 'HUMAN_ESCALATION' ? 'crit' : ''}`} href={`#/decisions/${d.id}`}>
                      <Chip cls={DECISION_CLASS[d.decision]}>{d.decision}</Chip>
                      <div><b>{d.incident_id}</b> <span className="mut">
                        <Chip cls={RISK_CLASS[d.risk_level]}>{d.risk_level}</Chip> {score(d.confidence_score)} · {timeAgo(d.created_at)}
                      </span></div>
                    </a>
                  ))}
                </div>
                <p><a href="#/decisions">View all decisions</a></p>
              </Card>
            </div>
          </>
        )
      }}
    </State>
  )
}
