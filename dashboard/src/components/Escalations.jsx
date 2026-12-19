import React, { useState } from 'react'
import { api } from '../api.js'
import { OUTCOME_CLASS, RISK_CLASS, timeAgo } from '../format.js'
import { useLoad } from '../hooks.js'
import { Card, Chip, State } from './ui.jsx'

function ReviewForm({ outcome, onDone, onCancel, id }) {
  const [reviewer, setReviewer] = useState(() => localStorage.getItem('tc-reviewer') || '')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await api.review(id, { outcome, reviewer, note })
      localStorage.setItem('tc-reviewer', reviewer.trim())
      onDone(outcome)
    } catch (err) {
      setError(err)
      setBusy(false)
      if (err.status === 409) onDone(null) // stale: refresh the queue
    }
  }

  return (
    <form className="reviewform" onSubmit={submit}>
      <label>Your name
        <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} maxLength={100} required autoFocus />
      </label>
      <label>Note (optional)
        <textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} rows={2} />
      </label>
      {error && <div className="notice bad" role="alert">{error.message}</div>}
      <div className="row">
        <button className={`btn ${outcome === 'APPROVED' ? 'pri' : ''}`} disabled={busy || !reviewer.trim()}>
          {busy ? 'Saving...' : `Confirm ${outcome === 'APPROVED' ? 'approval' : 'rejection'}`}
        </button>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  )
}

export default function Escalations() {
  const q = useLoad(() => Promise.all([api.pending(), api.reviews(20)]), [])
  const [open, setOpen] = useState(null) // { id, outcome }
  const [message, setMessage] = useState(null)

  function done(outcome) {
    setOpen(null)
    if (outcome) setMessage(`Review recorded (${outcome}). This system executes no actions; it only records the decision.`)
    q.reload()
  }

  return (
    <State {...q}>
      {([pending, reviews]) => (
        <>
          <h1>Escalation queue</h1>
          {message && <div className="notice good" role="status">{message}</div>}
          <Card title="Waiting for a human decision">
            {pending.length === 0 && <p className="mut">Nothing is waiting for review.</p>}
            <div className="scroll">
              <table>
                <thead><tr><th>Incident</th><th>Proposed action</th><th>Risk</th><th>Why escalated</th><th>Waiting</th><th /></tr></thead>
                <tbody>
                  {pending.map((e) => (
                    <React.Fragment key={e.id}>
                      <tr className="crit">
                        <td><b>{e.incident_id}</b></td>
                        <td>{e.proposed_action || <span className="mut">Not recorded</span>}</td>
                        <td><Chip cls={RISK_CLASS[e.risk_level]}>{e.risk_level}</Chip></td>
                        <td className="mut">{e.reasons.join('; ')}</td>
                        <td className="mut">{timeAgo(e.created_at)}</td>
                        <td className="right nowrap">
                          <a className="small" href={`#/decisions/${e.decision_id}`}>Details</a>{' '}
                          <button className="btn pri" onClick={() => setOpen({ id: e.id, outcome: 'APPROVED' })}>Approve</button>{' '}
                          <button className="btn" onClick={() => setOpen({ id: e.id, outcome: 'REJECTED' })}>Reject</button>
                        </td>
                      </tr>
                      {open && open.id === e.id && (
                        <tr><td colSpan={6}>
                          <ReviewForm id={e.id} outcome={open.outcome} onDone={done} onCancel={() => setOpen(null)} />
                        </td></tr>
                      )}
                    </React.Fragment>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
          <Card title="Review history">
            {reviews.length === 0 && <p className="mut">No reviews yet.</p>}
            {reviews.length > 0 && (
              <div className="scroll">
                <table>
                  <thead><tr><th>Incident</th><th>Outcome</th><th>Reviewer</th><th>Note</th><th>When</th></tr></thead>
                  <tbody>
                    {reviews.map((r) => (
                      <tr key={r.id}>
                        <td><b>{r.incident_id}</b></td>
                        <td><Chip cls={OUTCOME_CLASS[r.outcome]}>{r.outcome}</Chip></td>
                        <td>{r.reviewer}</td>
                        <td className="mut">{r.note}</td>
                        <td className="mut">{timeAgo(r.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <p className="mut small">Reviews are appended to the audit log. Nothing is edited or deleted.</p>
          </Card>
        </>
      )}
    </State>
  )
}
