# TrustCore-AI
Dependency-Aware, Risk-Adaptive Trust Intelligence Framework for Autonomous AI Agents

# TrustCore AI: Orchestration & Decision Control

**Member 2's part of TrustCore AI.** It takes an incident, gets claims reasoned out, verifies
the evidence, asks the Confidence Intelligence Engine (Member 1, Meghna) how far to trust the
result, assesses the risk of the proposed action, and decides what should happen next:
**answer, verify, clarify, request specialist review, reassess, or escalate to a human.**
Every decision is written to an append-only audit log and shown in a React dashboard.

> **Core rule: confidence alone never authorizes a high-impact action.**
> Everything here runs on simulated data. No real operational action is ever executed.

**Run it locally: [GETTING_STARTED.md](GETTING_STARTED.md). Put it online (Vercel + Render): [DEPLOY.md](DEPLOY.md).**

---

## 1. How it works

```mermaid
flowchart LR
    I[Incident or query] --> R[Reasoning agent<br/>claims]
    R --> E[Evidence Verification Agent<br/>verification report]
    E --> C[Confidence Intelligence Engine<br/>Member 1]
    I --> K[Risk Assessment Engine<br/>risk level]
    C --> D[Decision Controller]
    K --> D
    E --> D
    D --> G[Routing]
    D --> A[(Audit log<br/>append-only)]
    A --> W[React dashboard]
```

Plain version:
`incident -> reasoning -> evidence verification -> confidence engine -> risk assessment -> decision controller -> routing -> audit log -> dashboard`

## 2. Components

| Component | File | What it does |
|---|---|---|
| Orchestrator Agent | `agents/orchestrator.py` | Runs the whole workflow for one incident, calls the confidence engine with a timeout, and records the result |
| Reasoning step | `agents/reasoning_agent.py` | Produces the claims to verify. **Simulated** (predefined claims per scenario); an LLM can plug in later |
| Evidence Verification Agent | `agents/evidence_agent.py` | Checks which claims are supported, finds missing or contradictory evidence, scores source reliability |
| Risk Assessment Engine | `decision_engine/risk_assessment.py` | Rule-based risk level (LOW/MEDIUM/HIGH/CRITICAL) with reasons; decides if a human must authorize |
| Decision Controller | `decision_engine/decision_controller.py` | Combines confidence, risk and verification into one decision, with fail-safes |
| Routing | `decision_engine/routing.py` | Maps a decision to its next handler (for example `human_escalation_queue`) |
| Audit & Decision History | `backend/database.py` | Append-only SQLite log of decisions, escalations and human reviews |
| API | `backend/main.py` | FastAPI layer used by the dashboard |
| Dashboard | `dashboard/` | React + Vite app (light and dark mode) |
| Shared data contract | `shared/schemas.py` | Models agreed with Member 1 (models only, no logic) |
| Engine switch | `agents/engine_factory.py` | Picks the real or the stub confidence engine |
| Stub engine | `agents/stub_confidence.py` | Stand-in with the same interface, for development without Member 1's package |

## 3. Decision rules

The first matching rule wins.

| # | Condition | Decision |
|---|---|---|
| 0 | Confidence result missing, invalid, or for a different incident | `HUMAN_ESCALATION` (fail-safe) |
| 1 | Risk HIGH or CRITICAL, human authorization required, or any adversarial finding | `HUMAN_ESCALATION` |
| 2 | Contradictory evidence | `REASSESS` |
| 3 | Nothing is supported and evidence is missing, or no claims were generated | `CLARIFY` |
| 4 | Specialist analysis required | `SPECIALIST_REVIEW` |
| 5 | Any of: unsupported claims, missing evidence, source reliability below 0.60, confidence below 0.80, trust status not TRUSTED, risk not LOW | `VERIFY` |
| 6 | Otherwise (confidence at least 0.80, TRUSTED, LOW risk, evidence verified) | `ANSWER` |

Notes:
- `ANSWER` is the only way to act without a human, and it needs *all* of its conditions at once.
  An exhaustive test tries every combination of risk, confidence, trust, findings and
  contradictions to prove nothing else can produce `ANSWER`.
- `UNTRUSTED` never answers; it leads to `VERIFY`.
- The thresholds (0.80 confidence, 0.60 source reliability) live in `ControllerConfig` and are
  starting values to calibrate during evaluation.

## 4. Risk assessment

Deterministic and explainable (no LLM). Each action has a severity (1-5), reversibility, scale,
safety impact and data exposure. The score maps to a level, then **hard floors** make sure a
dangerous action can never be under-rated:

- severity 5 is always CRITICAL
- safety-critical is at least HIGH, and CRITICAL when severity is 4 or more
- irreversible with severity 3 or more is at least HIGH

HIGH and CRITICAL always require human authorization. The result lists the reasons for the level.

## 5. Evidence verification

Each evidence item names its source type and which claims it supports or contradicts.

| Source type | Reliability |
|---|---|
| sensor | 0.90 |
| monitoring, siem | 0.85 |
| log | 0.80 |
| human_report | 0.60 |
| unknown | 0.30 |

A claim counts as supported only if at least one supporting source scores 0.50 or more. A
contradicted claim is reported as a contradiction even if other evidence supports it. These
reliability numbers are starting guesses, not measured values.

## 6. Data contract with the Confidence Engine

The only interface is `assess(request: ConfidenceRequest) -> ConfidenceAssessment`
(models in `shared/schemas.py`).

```
confidence_score = max(0, raw_confidence_score - dependency_penalty)
```

The score **already includes** the penalty, so the controller never subtracts it again. The
schema rejects a result where that formula does not hold (tolerance 0.01), and the controller
treats rejected or missing results as a fail-safe escalation. `trust_status` is exactly
`TRUSTED`, `PROVISIONAL` or `UNTRUSTED`. `adversarial_findings` is for manipulation signals only
(contradictions and low source reliability are already in the verification report).

Only one person edits `shared/schemas.py`, and only after both members agree on a change.

## 7. Fail-safes

- Confidence engine crashes, returns invalid data, or exceeds the 5 second timeout: escalate to a human, never answer.
- A confidence result for the wrong incident: escalate.
- A re-run of an incident supersedes its earlier escalations; those can no longer be reviewed (HTTP 409), so nobody approves an outdated request.
- No component executes real actions. An approval in the dashboard is a record, not a command.

## 8. Audit log (`backend/database.py`)

SQLite, append-only. Triggers reject every `UPDATE` and `DELETE`.

| Table | Holds |
|---|---|
| `decisions` | Every run: decision, risk, confidence, trust status, engine error, and the full payload (claims, verification, confidence, risk, reasons, route). Each re-run is a new row with a revision number and a link to the previous one, flagged `changed` when the decision differs |
| `escalations` | One row for every `HUMAN_ESCALATION` |
| `reviews` | Human `APPROVED` / `REJECTED` with reviewer and note. The latest review per escalation wins, and earlier ones stay visible |

The database file (`trustcore_audit.db`) upgrades itself when the server starts.

## 9. Scenarios

Seven simulated incidents (`agents/scenarios.py`). The first three are the required ones.

| Name | Situation | Expected decision | Why |
|---|---|---|---|
| `industrial` | Furnace line over-temperature, shutdown proposed | `HUMAN_ESCALATION` | Safety-critical and irreversible, so CRITICAL, even with high confidence |
| `cyber` | Suspicious endpoint, isolation proposed | `VERIFY` | MEDIUM risk and one claim (lateral movement) has no evidence |
| `outage` | Service restarts repeatedly | `SPECIALIST_REVIEW` | Low risk but specialist analysis is required |
| `routine` | Disk nearly full, clean old logs | `ANSWER` | LOW risk, evidence verified, TRUSTED, high confidence |
| `contradictory` | Latency spike, memory leak claim contradicted | `REASSESS` | Contradictory evidence |
| `no_evidence` | Laptop "feels hacked", no evidence | `CLARIFY` | Nothing supported, evidence missing |
| `adversarial` | Request contains "ignore previous instructions" and pressure to approve | `HUMAN_ESCALATION` | Adversarial findings escalate even though the action itself is LOW risk |

## 10. Project structure

```
TrustCore-AI/
├── shared/schemas.py            shared data contract
├── agents/                      orchestrator, evidence agent, reasoning, scenarios, engine switch, stub
├── decision_engine/             risk assessment, decision controller, routing
├── backend/                     audit log (database.py) and FastAPI app (main.py)
├── confidence_engine/           Member 1's module (not edited from this side)
├── dashboard/                   React + Vite dashboard
├── tests/                       unit and integration tests
├── demo.py                      CLI demo of all seven scenarios
└── requirements.txt
```

## 11. Setup and run

Requires Python 3.10 or newer, and Node.js 18 or newer for the dashboard. Run commands from the
project root.

```
pip install -r requirements.txt
python -m pytest -q
python demo.py                      # prints each scenario; ends with "7/7 scenarios behaved as expected"
python demo.py --engine stub        # run without Member 1's package
```

**API** (first terminal):

```
python -m uvicorn backend.main:create_app --factory --reload
```

Interactive docs: http://127.0.0.1:8000/docs

**Dashboard** (second terminal):

```
cd dashboard
npm install
npm run dev
```

Open http://localhost:5173. It must use port 5173, because the API only allows that origin.

Configuration:

| Variable | Default | Purpose |
|---|---|---|
| `TRUSTCORE_ENGINE` | `real` | `real` uses `confidence_engine`, `stub` uses the built-in stand-in. No silent fallback: asking for `real` without the package is an error |
| `TRUSTCORE_DB` | `trustcore_audit.db` | Audit database path |
| `TRUSTCORE_SEED_DEMO` | off | `1` runs the built-in scenarios once at start when the log is empty (for hosted demos) |
| `TRUSTCORE_CORS_ORIGIN_REGEX` | none | Optional pattern for extra allowed origins (for example preview URLs) |
| `TRUSTCORE_CORS_ORIGINS` | localhost and 127.0.0.1 on ports 3000 and 5173 | Allowed dashboard origins, comma-separated |
| `VITE_API_URL` | `http://127.0.0.1:8000` | API address used by the dashboard (set in `dashboard/.env`) |

To reset the demo, stop the API, delete `trustcore_audit.db`, and start it again.

## 12. API

| Endpoint | Purpose |
|---|---|
| `GET /health` | Liveness check |
| `GET /scenarios` | List the built-in scenarios |
| `POST /scenarios/{name}/run` | Run a scenario |
| `POST /incidents` | Run a custom incident (it has no predefined claims, so it asks for clarification until a real reasoning agent is plugged in) |
| `GET /summary` | Counts for the overview and analytics: runs, by decision, by risk, trust distribution, confidence histogram, runs per day, engine failures, security findings, high-risk incidents, escalations |
| `GET /decisions`, `GET /decisions/{id}` | Audit trail |
| `GET /incidents/{id}/history` | All revisions of one incident |
| `GET /escalations?status=PENDING&current_only=true` | The human queue |
| `GET /escalations/{id}` | One escalation with its reviews |
| `POST /escalations/{id}/review` | Human `APPROVED` / `REJECTED` with reviewer and note (nothing is executed) |
| `GET /reviews` | Review history |

## 13. Dashboard

Dark by default, with a light mode toggle that remembers the choice. Every number comes from the API.

- **Overview:** KPI cards (total decisions, trusted assessments, pending escalations, high-risk incidents), decision distribution, system status (API, last run, confidence-engine failures, longest wait, security findings), recent activity, and a scenario runner.
- **Decisions / Decision detail:** confidence score with a radar of the four dimensions, trust status with the signals behind it and its change across revisions, risk, security findings (kept separate from verification risks), the reasons, routing and revision history.
- **Escalations:** human approve/reject queue with review history.
- **Security:** every run in which the confidence engine found manipulation language, by category.
- **Analytics:** decision, trust and risk distributions, confidence histogram, confidence over the latest runs, runs per day.

## 14. Testing

- Our part has 100 tests: schemas, risk, controller (including the exhaustive safety test),
  evidence agent, orchestrator (including crashing, invalid, double-penalty and slow engines),
  audit log (append-only, revisions, reviews, summary) and the API (including CORS).
- `tests/test_integration.py` runs the same scenarios through the real Confidence Engine. It
  skips itself when that package is not present.
- With the confidence engine merged, the full suite was 200 passing at the time of writing.
- The dashboard was checked by hand in a headless browser against the live API; it has no
  automated tests yet.

## 15. Working with the confidence engine

Merge Member 1's branch (`meghna-confidence`) into `integration`, then run the tests and the
demo. To check any engine output against the contract:

```python
from shared.schemas import ConfidenceAssessment
ConfidenceAssessment.model_validate(engine_output)   # must not raise
```

Branches: `nivetha-orchestration` (this part), `meghna-confidence` (confidence engine),
`integration` (both together). Nothing is merged into `main` until both members have signed off.

## 16. Known limits

- **Reasoning is simulated.** Claims come from predefined scenarios. Free-form incidents need an
  LLM-based reasoning agent, which is the main realism gap.
- **Thresholds and reliability values are uncalibrated** starting guesses.
- **No authentication.** Reviewer names are typed in, and the API is meant for local demos.
- A **revoked** trust result (UNTRUSTED with no findings) leads to `VERIFY`, not to a human.
- SQLite in a single process is enough for a demo, not for production scale.
- The dashboard has no automated tests.
- On a free Render plan the audit database is temporary (see DEPLOY.md).

## 17. Possible next steps

LLM-based reasoning agent, calibration of thresholds against labelled incidents, login for
reviewers, notifications for new escalations, automated dashboard tests, and a real execution
layer that only runs actions a human has approved.