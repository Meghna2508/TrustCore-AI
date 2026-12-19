"""Audit & Decision History: an append-only SQLite log.

Rows are never updated or deleted (enforced by triggers). Re-running an
incident appends a NEW row that points at the previous one, so changed
decisions and escalations stay fully traceable.
"""
import json
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from shared.schemas import DecisionType, RiskLevel

SCHEMA = """
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    revision INTEGER NOT NULL,
    supersedes_id INTEGER REFERENCES decisions(id),
    decision TEXT NOT NULL,
    changed INTEGER NOT NULL,          -- 1 if decision differs from previous revision
    risk_level TEXT NOT NULL,
    requires_human INTEGER NOT NULL,
    confidence_score REAL,             -- NULL if the engine gave nothing usable
    trust_status TEXT,
    engine_error TEXT,
    payload TEXT NOT NULL              -- full run: claims, verification, confidence, risk, decision
);
CREATE INDEX IF NOT EXISTS idx_decisions_incident ON decisions(incident_id, id);

CREATE TABLE IF NOT EXISTS escalations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    decision_id INTEGER NOT NULL REFERENCES decisions(id),
    incident_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    reasons TEXT NOT NULL              -- JSON list
);

CREATE TRIGGER IF NOT EXISTS decisions_no_update BEFORE UPDATE ON decisions
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS decisions_no_delete BEFORE DELETE ON decisions
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS escalations_no_update BEFORE UPDATE ON escalations
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS escalations_no_delete BEFORE DELETE ON escalations
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;

CREATE TABLE IF NOT EXISTS reviews (        -- human approve/reject; latest per escalation wins
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    escalation_id INTEGER NOT NULL REFERENCES escalations(id),
    decision_id INTEGER NOT NULL REFERENCES decisions(id),
    incident_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('APPROVED', 'REJECTED')),
    reviewer TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT ''
);
CREATE TRIGGER IF NOT EXISTS reviews_no_update BEFORE UPDATE ON reviews
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS reviews_no_delete BEFORE DELETE ON reviews
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
"""

REVIEW_OUTCOMES = ("APPROVED", "REJECTED")

_ESCALATION_SQL = """
SELECT e.*,
       COALESCE((SELECT r.outcome FROM reviews r WHERE r.escalation_id = e.id
                 ORDER BY r.id DESC LIMIT 1), 'PENDING') AS status,
       EXISTS (SELECT 1 FROM decisions d WHERE d.incident_id = e.incident_id
               AND d.id > e.decision_id) AS superseded,
       (SELECT json_extract(d.payload, '$.proposed_action') FROM decisions d
        WHERE d.id = e.decision_id) AS proposed_action
FROM escalations e"""


class EscalationNotFound(KeyError):
    pass


class StaleEscalation(Exception):
    """The incident was re-run after this escalation, so it is no longer current."""


def _decision_row(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    d["changed"] = bool(d["changed"])
    d["requires_human"] = bool(d["requires_human"])
    d["payload"] = json.loads(d["payload"])
    return d


def _escalation_row(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    d["reasons"] = json.loads(d["reasons"])
    if "superseded" in d:
        d["superseded"] = bool(d["superseded"])
    return d


class AuditLog:
    def __init__(self, path: str = "trustcore_audit.db"):
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA)

    def record(self, result) -> int:
        """Append one orchestrator RunResult. Returns the new decision id."""
        now = datetime.now(timezone.utc).isoformat()
        kind = result.decision.decision.value
        conf = result.confidence
        with self._lock, self._conn:  # one transaction
            prev = self._conn.execute(
                "SELECT id, revision, decision FROM decisions "
                "WHERE incident_id = ? ORDER BY id DESC LIMIT 1",
                (result.incident_id,)).fetchone()
            cur = self._conn.execute(
                "INSERT INTO decisions (incident_id, created_at, revision, supersedes_id, "
                "decision, changed, risk_level, requires_human, confidence_score, "
                "trust_status, engine_error, payload) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (result.incident_id, now,
                 prev["revision"] + 1 if prev else 1,
                 prev["id"] if prev else None,
                 kind,
                 int(bool(prev) and prev["decision"] != kind),
                 result.risk.level.value,
                 int(result.risk.requires_human_authorization),
                 conf.confidence_score if conf else None,
                 conf.trust_status.value if conf else None,
                 result.engine_error,
                 json.dumps(result.model_dump(mode="json"))))
            decision_id = cur.lastrowid
            assert decision_id is not None
            if kind == "HUMAN_ESCALATION":
                self._conn.execute(
                    "INSERT INTO escalations (decision_id, incident_id, created_at, "
                    "risk_level, reasons) VALUES (?,?,?,?,?)",
                    (decision_id, result.incident_id, now, result.risk.level.value,
                     json.dumps(result.decision.reasons)))
        return decision_id

    def _fetch(self, sql: str, params: tuple, convert) -> List[Dict[str, Any]]:
        with self._lock:
            return [convert(r) for r in self._conn.execute(sql, params).fetchall()]

    def get(self, decision_id: int) -> Optional[Dict[str, Any]]:
        rows = self._fetch("SELECT * FROM decisions WHERE id = ?", (decision_id,), _decision_row)
        return rows[0] if rows else None

    def latest(self, incident_id: str) -> Optional[Dict[str, Any]]:
        rows = self._fetch("SELECT * FROM decisions WHERE incident_id = ? "
                           "ORDER BY id DESC LIMIT 1", (incident_id,), _decision_row)
        return rows[0] if rows else None

    def history(self, incident_id: str) -> List[Dict[str, Any]]:
        """All revisions for one incident, oldest first."""
        return self._fetch("SELECT * FROM decisions WHERE incident_id = ? ORDER BY id",
                           (incident_id,), _decision_row)

    def recent(self, limit: int = 20) -> List[Dict[str, Any]]:
        return self._fetch("SELECT * FROM decisions ORDER BY id DESC LIMIT ?",
                           (limit,), _decision_row)

    def escalations(self, limit: int = 50, status: Optional[str] = None,
                    current_only: bool = False) -> List[Dict[str, Any]]:
        """Newest first. status: PENDING | APPROVED | REJECTED (latest review wins).
        current_only hides escalations whose incident was re-run since."""
        where, params = [], []
        if status:
            where.append("status = ?")
            params.append(status)
        if current_only:
            where.append("superseded = 0")
        clause = ("WHERE " + " AND ".join(where)) if where else ""
        return self._fetch(f"SELECT * FROM ({_ESCALATION_SQL}) {clause} ORDER BY id DESC LIMIT ?",
                           tuple(params) + (limit,), _escalation_row)

    def get_escalation(self, escalation_id: int) -> Optional[Dict[str, Any]]:
        rows = self._fetch(f"SELECT * FROM ({_ESCALATION_SQL}) WHERE id = ?",
                           (escalation_id,), _escalation_row)
        return rows[0] if rows else None

    def record_review(self, escalation_id: int, outcome: str, reviewer: str,
                      note: str = "") -> Dict[str, Any]:
        """Append a human review. Raises EscalationNotFound, StaleEscalation, ValueError."""
        if outcome not in REVIEW_OUTCOMES:
            raise ValueError(f"outcome must be one of {REVIEW_OUTCOMES}")
        reviewer = (reviewer or "").strip()
        if not reviewer:
            raise ValueError("reviewer is required")
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._conn:
            esc = self._conn.execute(
                "SELECT id, decision_id, incident_id, "
                "EXISTS (SELECT 1 FROM decisions d WHERE d.incident_id = e.incident_id "
                "AND d.id > e.decision_id) AS superseded FROM escalations e WHERE id = ?",
                (escalation_id,)).fetchone()
            if esc is None:
                raise EscalationNotFound(escalation_id)
            if esc["superseded"]:
                raise StaleEscalation("This escalation was superseded by a newer run of the "
                                      "same incident; review the latest one instead.")
            cur = self._conn.execute(
                "INSERT INTO reviews (escalation_id, decision_id, incident_id, created_at, "
                "outcome, reviewer, note) VALUES (?,?,?,?,?,?,?)",
                (escalation_id, esc["decision_id"], esc["incident_id"], now, outcome,
                 reviewer, note or ""))
            return dict(self._conn.execute("SELECT * FROM reviews WHERE id = ?",
                                           (cur.lastrowid,)).fetchone())

    def reviews(self, escalation_id: Optional[int] = None,
                limit: int = 50) -> List[Dict[str, Any]]:
        """Newest first, optionally for one escalation."""
        if escalation_id is None:
            return self._fetch("SELECT * FROM reviews ORDER BY id DESC LIMIT ?", (limit,), dict)
        return self._fetch("SELECT * FROM reviews WHERE escalation_id = ? ORDER BY id DESC LIMIT ?",
                           (escalation_id, limit), dict)

    def summary(self) -> Dict[str, Any]:
        """Counts for the dashboard overview."""
        with self._lock:
            q = self._conn.execute
            by_decision = {d.value: 0 for d in DecisionType}
            for r in q("SELECT decision, COUNT(*) AS n FROM decisions GROUP BY decision"):
                by_decision[r["decision"]] = r["n"]
            by_risk = {r.value: 0 for r in RiskLevel}
            for r in q("SELECT risk_level, COUNT(*) AS n FROM decisions GROUP BY risk_level"):
                by_risk[r["risk_level"]] = r["n"]
            out = {
                "total_runs": q("SELECT COUNT(*) FROM decisions").fetchone()[0],
                "incidents": q("SELECT COUNT(DISTINCT incident_id) FROM decisions").fetchone()[0],
                "changed_decisions": q("SELECT COUNT(*) FROM decisions WHERE changed = 1").fetchone()[0],
                "last_run_at": q("SELECT MAX(created_at) FROM decisions").fetchone()[0],
                "by_decision": by_decision,
                "by_risk": by_risk,
            }
            trust = {"TRUSTED": 0, "PROVISIONAL": 0, "UNTRUSTED": 0, "UNAVAILABLE": 0}
            for r in q("SELECT COALESCE(trust_status, 'UNAVAILABLE') AS t, COUNT(*) AS n "
                       "FROM decisions GROUP BY t"):
                trust[r["t"]] = r["n"]
            hist = [0] * 10
            for r in q("SELECT MIN(CAST(confidence_score * 10 AS INTEGER), 9) AS b, COUNT(*) AS n "
                       "FROM decisions WHERE confidence_score IS NOT NULL GROUP BY b"):
                hist[r["b"]] = r["n"]
            days = q("SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS runs, "
                     "SUM(decision = 'HUMAN_ESCALATION') AS escalations FROM decisions "
                     "GROUP BY day ORDER BY day DESC LIMIT 30").fetchall()
            out.update({
                "trust": trust,
                "confidence_histogram": [
                    {"bucket": f"{i / 10:.1f}-{(i + 1) / 10:.1f}", "count": n} for i, n in enumerate(hist)],
                "runs_by_day": [dict(d) for d in reversed(days)],
                "engine_failures": q("SELECT COUNT(*) FROM decisions WHERE engine_error IS NOT NULL").fetchone()[0],
                "adversarial_runs": q(
                    "SELECT COUNT(*) FROM decisions WHERE COALESCE(json_array_length("
                    "json_extract(payload, '$.confidence.adversarial_findings')), 0) > 0").fetchone()[0],
                "high_risk_incidents": q(
                    "SELECT COUNT(*) FROM decisions d WHERE d.risk_level IN ('HIGH', 'CRITICAL') "
                    "AND d.id = (SELECT MAX(id) FROM decisions WHERE incident_id = d.incident_id)").fetchone()[0],
            })
        current = self.escalations(limit=100000, current_only=True)
        out["escalations"] = {s: sum(1 for e in current if e["status"] == s)
                              for s in ("PENDING", "APPROVED", "REJECTED")}
        waiting = [e["created_at"] for e in current if e["status"] == "PENDING"]
        out["oldest_pending_at"] = min(waiting) if waiting else None
        return out

    def close(self) -> None:
        with self._lock:
            self._conn.close()