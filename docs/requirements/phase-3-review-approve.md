# Phase 3 Requirements — Review and Approve

EAR format. `review_service.py` (business logic + RBAC, unit-tested
directly) + `api.py` (thin stdlib HTTP wrapper, demo-tested via curl, not
unit-tested — see docs/decisions/03-review-approve.md for why).

| ID | EAR statement | Source | Test |
|---|---|---|---|
| REQ-P3-001 | **Ubiquitous.** Any of the three quote specialists (an interchangeable pool) shall be able to record the specialist decision on a quote. | Q&A round 2 | `test_specialist_can_approve_quote_not_prepared_by_self`, `test_any_of_three_specialists_can_approve_interchangeable_pool` |
| REQ-P3-002 | **Unwanted behavior.** If the acting specialist is the quote's own `prepared_by`, then the system shall deny the approval (separation of duties). | Q&A round 2 | `test_specialist_blocked_from_approving_own_prepared_quote` |
| REQ-P3-003 | **Ubiquitous.** Only the exact routed `approver_id` (after backup resolution) shall be able to record the manager/VP decision. | Q&A round 2 | `test_manager_can_approve_when_routed_approver_id_matches`, `test_non_routed_manager_cannot_approve` |
| REQ-P3-004 | **Ubiquitous.** A `specialist_only` quote shall be considered fully approved once the specialist decision alone is `approved` (`approver_decision` pre-set to `not_required`). | approval_rules.md #1 | `test_specialist_only_quote_fully_approved_after_specialist_decision_alone` |
| REQ-P3-005 | **Ubiquitous.** An `approver_required` quote shall require both the specialist decision and the approver decision to be `approved` before it is fully approved. | approval_rules.md #1 | `test_approver_required_quote_needs_both_specialist_and_manager_approval` |
| REQ-P3-006 | **Unwanted behavior.** If either decision on a quote is `rejected`, then the system shall treat the quote as finally rejected and deny further decisions on it. | Challenge.md "no quote reaches a customer without approval" | `test_reject_by_authorized_actor_sets_final_rejected_state` |
| REQ-P3-007 | **Unwanted behavior.** If the acting user ID is not a known specialist or the routed approver, then the system shall deny the action. | Challenge.md Part 3 step 3 (RBAC) | `test_unknown_user_id_is_denied` |
| REQ-P3-008 | **Unwanted behavior.** If a quote's status is `duplicate`, then the system shall deny any approve/reject action on it. | Q&A round 3 (decision 5) | `test_duplicate_quote_cannot_be_approved_or_rejected` |
| REQ-P3-009 | **Ubiquitous.** The pending-list endpoint shall exclude duplicate drafts entirely and shall show each role only the quotes awaiting *that* role's decision. | Q&A round 3 (decision 5) | `test_list_pending_filters_by_role` |

**Stub, explained:** editing a quote's lines/discount is not implemented.
Production behavior: an edit would re-run Phase 1 (pricing/stock) and
Phase 2 (routing) for that draft, write a new audit entry capturing the
before/after of every changed field (price, totals, tier, approver), and
reset both `specialist_decision` and `approver_decision` to `None` since a
changed quote needs fresh sign-off, not carried-over approval.

**RBAC, explained:** `X-User-Id` header only, per the challenge's explicit
allowance ("a simple check is enough"). Production version: real
authentication (Midway/IAM-backed identity), authorization via a proper
role/permission service instead of a static approvers table, and the header
check replaced by a verified claim from the auth layer, not a client-supplied
value.
