"""In-memory trust revocation registry.

The shared contract identifies an assessment by ``incident_id`` only.  There is
no agent identifier in ``ConfidenceRequest``, so revocation is incident-scoped
for this prototype.  Records are held in process memory only; they are not
persisted across restarts.
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger(__name__)


class RevocationRecord(BaseModel):
    """An immutable record of an incident-level trust revocation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    subject_id: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    revoked_by: str | None = None
    revoked_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TrustRevocationRegistry:
    """Thread-safe, in-memory registry of revoked assessment subjects.

    ``subject_id`` is the ``incident_id`` from ``ConfidenceRequest`` for the
    current prototype.  A future contract may add a distinct agent identifier;
    the registry already accepts an explicit subject id so that change would not
    require a redesign.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._records: dict[str, RevocationRecord] = {}

    def revoke(
        self,
        subject_id: str,
        reason: str,
        revoked_by: str | None = None,
    ) -> RevocationRecord:
        """Revoke ``subject_id``, replacing any existing revocation record."""
        if not isinstance(subject_id, str) or not subject_id.strip():
            raise ValueError("subject_id must be a non-empty string")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("reason must be a non-empty string")

        record = RevocationRecord(
            subject_id=subject_id,
            reason=reason,
            revoked_by=revoked_by,
        )
        with self._lock:
            self._records[subject_id] = record
        logger.info("Trust revoked for subject %s: %s", subject_id, reason)
        return record

    def reinstate(self, subject_id: str) -> bool:
        """Remove a revocation.  Returns ``True`` if a record was removed."""
        with self._lock:
            removed = self._records.pop(subject_id, None)
        if removed is not None:
            logger.info("Trust reinstated for subject %s", subject_id)
        return removed is not None

    def is_revoked(self, subject_id: str) -> bool:
        """Return whether ``subject_id`` is currently revoked."""
        with self._lock:
            return subject_id in self._records

    def get(self, subject_id: str) -> RevocationRecord | None:
        """Return the active revocation record, if any."""
        with self._lock:
            return self._records.get(subject_id)

    def list_active(self) -> list[RevocationRecord]:
        """Return active records, ordered deterministically by subject id."""
        with self._lock:
            return sorted(self._records.values(), key=lambda record: record.subject_id)

    def clear(self) -> None:
        """Remove every active revocation.  Intended for tests and shutdown."""
        with self._lock:
            self._records.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._records)
