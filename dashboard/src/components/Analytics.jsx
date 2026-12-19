import React from 'react'
import { api } from '../api.js'
import { DECISION_COLOR, RISK_COLOR, TRUST_COLOR } from '../format.js'
import { useLoad } from '../hooks.js'
import { DayBars, HBars, Histogram, LineChart } from './Charts.jsx'
import { Card, State } from './ui.jsx'

const rowsOf = (obj, colors, labels = {}) =>
  Object.entries(obj).map(([k, n]) => ({ key: k, label: labels[k] || k.replace(/_/g, ' '), count: n, color: colors[k] }))

export default function Analytics() {
  const q = useLoad(() => Promise.all([api.summary(), api.decisions(200)]), [])
  return (
    <State {...q}>
      {([s, decisions]) => {
        const runs = [...decisions].reverse().filter((d) => d.confidence_score != null).slice(-40)
        const points = runs.map((d) => ({ id: d.id, y: d.confidence_score, color: DECISION_COLOR[d.decision], incident: d.incident_id, decision: d.decision }))
        return (
          <>
            <h1>Analytics</h1>
            <p className="mut">Computed from {s.total_runs} recorded run{s.total_runs === 1 ? '' : 's'}. Nothing here is estimated.</p>
            <div className="grid3">
              <Card title="Decision statistics"><HBars rows={rowsOf(s.by_decision, DECISION_COLOR)} /></Card>
              <Card title="Trust status distribution">
                <HBars rows={rowsOf(s.trust, TRUST_COLOR, { UNAVAILABLE: 'No result' })} />
              </Card>
              <Card title="Risk-level distribution"><HBars rows={rowsOf(s.by_risk, RISK_COLOR)} /></Card>
            </div>
            <div className="grid2eq">
              <Card title="Confidence score distribution">
                <Histogram buckets={s.confidence_histogram} />
              </Card>
              <Card title="Confidence over the latest runs">
                {points.length >= 3 ? <LineChart points={points} />
                  : <p className="mut">A trend needs at least 3 runs with a confidence score. There {points.length === 1 ? 'is' : 'are'} {points.length} so far.</p>}
                <p className="mut small">Dot colour shows the decision taken.</p>
              </Card>
            </div>
            <Card title="Runs per day">
              {s.runs_by_day.length >= 2 ? <DayBars days={s.runs_by_day} />
                : <p className="mut">Daily history appears once runs exist on at least 2 different days.</p>}
              <p className="mut small">Blue: all runs. Red: runs escalated to a human.</p>
            </Card>
          </>
        )
      }}
    </State>
  )
}
