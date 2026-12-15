"""Single job: the app's own SQLite data store (quotes, approvals, audit).

This is NOT the Ridgeline reporting database - it is our own read-write
store for pipeline output and human review state, per product.md steering
("Database should be READ ONLY" applies to reporting_db.py, not this one).
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS quotes (
    draft_id TEXT PRIMARY KEY,
    rfq_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    prepared_by TEXT NOT NULL,
    status TEXT NOT NULL,              -- specialist_only | approver_required | duplicate
    net_total TEXT NOT NULL,           -- Decimal stored as string, never float
    effective_discount_pct TEXT NOT NULL,
    approver_id TEXT,
    duplicate_of TEXT,
    specialist_review_flags TEXT NOT NULL,  -- JSON list of {line, reason}
    specialist_decision TEXT,          -- NULL | approved | rejected
    specialist_decided_by TEXT,
    approver_decision TEXT,            -- NULL | not_required | approved | rejected
    approver_decided_by TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    before_json TEXT,
    after_json TEXT,
    at TEXT NOT NULL
);
"""


@dataclass
class QuoteRecord:
    draft_id: str
    rfq_id: str
    customer_id: str
    prepared_by: str
    status: str
    net_total: str
    effective_discount_pct: str
    approver_id: Optional[str]
    duplicate_of: Optional[str]
    specialist_review_flags: list
    specialist_decision: Optional[str]
    specialist_decided_by: Optional[str]
    approver_decision: Optional[str]
    approver_decided_by: Optional[str]
    created_at: str


class Store:
    """Thin SQLite wrapper. One job: persistence, no business rules."""

    def __init__(self, db_path: str | Path):
        self._db_path = str(db_path)
        self._conn = sqlite3.connect(self._db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def upsert_quote(self, q: QuoteRecord) -> None:
        self._conn.execute(
            """
            INSERT INTO quotes (
                draft_id, rfq_id, customer_id, prepared_by, status, net_total,
                effective_discount_pct, approver_id, duplicate_of,
                specialist_review_flags, specialist_decision,
                specialist_decided_by, approver_decision, approver_decided_by,
                created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(draft_id) DO UPDATE SET
                status=excluded.status,
                net_total=excluded.net_total,
                effective_discount_pct=excluded.effective_discount_pct,
                approver_id=excluded.approver_id,
                duplicate_of=excluded.duplicate_of,
                specialist_review_flags=excluded.specialist_review_flags,
                specialist_decision=excluded.specialist_decision,
                specialist_decided_by=excluded.specialist_decided_by,
                approver_decision=excluded.approver_decision,
                approver_decided_by=excluded.approver_decided_by
            """,
            (
                q.draft_id, q.rfq_id, q.customer_id, q.prepared_by, q.status,
                q.net_total, q.effective_discount_pct, q.approver_id,
                q.duplicate_of, json.dumps(q.specialist_review_flags),
                q.specialist_decision, q.specialist_decided_by,
                q.approver_decision, q.approver_decided_by, q.created_at,
            ),
        )
        self._conn.commit()

    def get_quote(self, draft_id: str) -> Optional[QuoteRecord]:
        row = self._conn.execute(
            "SELECT * FROM quotes WHERE draft_id = ?", (draft_id,)
        ).fetchone()
        return self._row_to_record(row) if row else None

    def list_quotes(self) -> list[QuoteRecord]:
        rows = self._conn.execute("SELECT * FROM quotes ORDER BY created_at").fetchall()
        return [self._row_to_record(r) for r in rows]

    def append_audit(
        self,
        draft_id: str,
        actor_id: str,
        action: str,
        before: Optional[dict],
        after: Optional[dict],
        at: str,
    ) -> None:
        self._conn.execute(
            "INSERT INTO audit_log (draft_id, actor_id, action, before_json, after_json, at) "
            "VALUES (?,?,?,?,?,?)",
            (
                draft_id, actor_id, action,
                json.dumps(before) if before is not None else None,
                json.dumps(after) if after is not None else None,
                at,
            ),
        )
        self._conn.commit()

    def audit_trail_for(self, draft_id: str) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM audit_log WHERE draft_id = ? ORDER BY id", (draft_id,)
        ).fetchall()
        return [
            {
                "id": r["id"],
                "draft_id": r["draft_id"],
                "actor_id": r["actor_id"],
                "action": r["action"],
                "before": json.loads(r["before_json"]) if r["before_json"] else None,
                "after": json.loads(r["after_json"]) if r["after_json"] else None,
                "at": r["at"],
            }
            for r in rows
        ]

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> QuoteRecord:
        return QuoteRecord(
            draft_id=row["draft_id"],
            rfq_id=row["rfq_id"],
            customer_id=row["customer_id"],
            prepared_by=row["prepared_by"],
            status=row["status"],
            net_total=row["net_total"],
            effective_discount_pct=row["effective_discount_pct"],
            approver_id=row["approver_id"],
            duplicate_of=row["duplicate_of"],
            specialist_review_flags=json.loads(row["specialist_review_flags"]),
            specialist_decision=row["specialist_decision"],
            specialist_decided_by=row["specialist_decided_by"],
            approver_decision=row["approver_decision"],
            approver_decided_by=row["approver_decided_by"],
            created_at=row["created_at"],
        )
