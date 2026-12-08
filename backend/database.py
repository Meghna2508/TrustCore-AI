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
"""


def _decision_row(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    d["changed"] = bool(d["changed"])
    d["requires_human"] = bool(d["requires_human"])
    d["payload"] = json.loads(d["payload"])
    return d


def _escalation_row(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    d["reasons"] = json.loads(d["reasons"])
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

    def escalations(self, limit: int = 50) -> List[Dict[str, Any]]:
        return self._fetch("SELECT * FROM escalations ORDER BY id DESC LIMIT ?",
                           (limit,), _escalation_row)

    def close(self) -> None:
        with self._lock:
            self._conn.close()