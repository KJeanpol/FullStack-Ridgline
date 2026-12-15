# Phase 4 Requirements — Audit

EAR format. `audit.py` (shape/policy) + `store.py` (persistence, append-only
table, never updated or deleted).

| ID | EAR statement | Source | Test |
|---|---|---|---|
| REQ-P4-001 | **Event-driven.** When the pipeline processes a draft, the system shall record an audit entry with actor `system:pipeline`, the action taken, and the resulting status. | approval_rules.md #12 | `test_audit_entry_created_on_pipeline_processing` |
| REQ-P4-002 | **Event-driven.** When a specialist or approver records a decision, the system shall record an audit entry with that user's ID as actor, the action (e.g. `specialist_approved`), and the before/after of the decision field that changed. | approval_rules.md #12 | `test_audit_entry_created_on_approve`, `test_audit_entry_created_on_reject` |
| REQ-P4-003 | **Ubiquitous.** Audit entries for a draft shall be retrievable in the chronological order they were recorded, and the log shall be append-only (no entry is ever updated or deleted). | approval_rules.md #12 | `test_audit_entries_ordered_chronologically_and_never_deleted` |
| REQ-P4-004 | **Ubiquitous.** The audit trail shall be queryable by `draft_id`, returning only that draft's entries. | Challenge.md "full record of who approved what, and when" | `test_audit_trail_queryable_by_draft_id` |
| REQ-P4-005 | **Event-driven.** When the router marks a draft as a duplicate, the system shall record an audit entry capturing which original `draft_id` it points to. | approval_rules.md #11/#12 | `test_duplicate_detection_is_audited` |
| REQ-P4-006 | **Ubiquitous.** The audit log shall persist in SQLite and survive a process restart (store closed and reopened against the same file). | Challenge.md "a simple data store is fine... SQLite" | `test_sqlite_store_persists_across_reconnect` |

**Decision (made under time pressure, recorded in `TODO.md` design-questions
log):** one audit row per action, storing a lightweight before/after of the
specific decision fields that changed (`specialist_decision`,
`approver_decision`, or `status`/`duplicate_of` for pipeline actions) rather
than a full quote snapshot. The full quote state is always reconstructable
by joining `quotes` to its `audit_log` rows on `draft_id`, so nothing is
lost — this just keeps each row small and easy to diff.

**Production version:** in production, `audit_log` would be an
append-only, immutable store (e.g. a DynamoDB table with no update/delete
IAM permission granted to the service role, or S3 Object Lock) rather than
a SQLite table any process with filesystem access could edit — see
`docs/decisions/04-production.md`.
