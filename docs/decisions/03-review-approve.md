# Phase 3 Decisions — Review and Approve

1. **Specialist pool is interchangeable; self-approval is blocked**
   (client's answer, round 3, Q2): any of S01/S02/S03 may give the
   specialist sign-off on a quote, except the one who prepared it
   (`prepared_by`). Manager/VP approval must come from the exact routed
   `approver_id` — no interchangeability there, since that identity already
   encodes the backup resolution.
2. **Duplicates are excluded from the pending queue entirely** (decided
   under time pressure, logged in `docs/requirements/TODO.md` design
   questions): `list_pending_for()` filters out `status: duplicate` before
   applying role filters, and `approve()`/`reject()` raise
   `InvalidTransition` if called on one. A duplicate is still queryable
   directly by `draft_id` for reference.
3. **RBAC is a header check (`X-User-Id`)**, exactly as the challenge
   allows ("a simple check is enough"). The role lookup goes through the
   same `approvers.csv`-backed `ReportingDB` as Phase 2's routing, so the
   RBAC and routing logic always agree on who is who.
4. **API layer is a thin stdlib `http.server` wrapper** (`app/api.py`,
   same style as the provided `mock_stock_api.py`) over `ReviewService`.
   Business logic/RBAC is unit-tested directly against `ReviewService`
   (11 tests, no sockets, fast); the HTTP layer itself is exercised by the
   demo (`DEMO.md`) rather than by a dedicated test suite, since it has no
   logic of its own beyond routing + header parsing.
5. **Stub, explained: editing a quote.** Not implemented. Production
   behavior: an edit (price override, line change) would re-run Phase 1
   (pricing/stock) and Phase 2 (routing) for that draft, write an audit
   entry with the before/after of every changed field, and reset both
   `specialist_decision` and `approver_decision` to `None` — a changed
   quote needs fresh sign-off, never a carried-over approval.
6. **Stub, explained: preventing double approvals / lost quotes.**
   `_decide()` raises `InvalidTransition` once a decision is already
   recorded for that role, which is enough to prevent a double-approval
   race in this exercise's single-process scope. Production version: the
   `UPDATE ... WHERE specialist_decision IS NULL` pattern (or a DynamoDB
   conditional write) so two concurrent approval requests can't both
   succeed — not built here, but the single-writer SQLite path makes the
   race window effectively closed already for this scale.
