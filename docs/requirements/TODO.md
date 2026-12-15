# Requirements without a test yet

Running backlog across all phases. A requirement lands here only when it has
an ID in a phase requirements file but no test implements it yet — never
silently dropped. Remove a line only when its test is written and the linked
requirement file is updated to `Status: Tested`.

Phase 1: none outstanding — all 14 requirements implemented; 13 are pytest
cases (`REQ-P1-001`…`013`), and `REQ-P1-014` (no writes to SAP/reporting DB)
is verified by code review instead (no mutating method exists on
`reporting_db.py`).

| Requirement | Phase | Why deferred | Needs |
|---|---|---|---|
| _(none currently)_ | | | |

## Design questions — resolved, written up in the owning phase's decision log

1. **Specialist and manager/VP review are independent queue entries**, not a
   sequential gate. A quote can sit in both queues at once; the specialist's
   sign-off is still required regardless of whether/when the manager acts.
2. **RBAC:** the three quote specialists are an interchangeable pool — any of
   them may give specialist sign-off. A specialist is blocked from approving
   a quote they themselves prepared (`prepared_by`). Manager/VP approval must
   come from the exact routed `approver_id` (after backup resolution).
3. **Requirements catalog scope:** EAR requirements built phase by phase;
   Part 4 (production) items get requirement IDs with "Verification:
   diagram/README," not a pytest entry.
4. **Audit granularity (decided under time pressure, Phase 4):** one audit
   row per action, storing a lightweight before/after of the decision fields
   that changed (`status`, `specialist_decision`, `approver_decision`), not a
   full quote object snapshot. Keeps audit rows small and diffable; the full
   quote state is always re-derivable from the quotes table joined to its
   audit trail by `draft_id`.
5. **Duplicates excluded from the Review & Approve pending queue (Phase 3):**
   a draft with `status: duplicate` never appears in `list_pending`; it is
   queryable directly by `draft_id` for reference, pointing at the original.
