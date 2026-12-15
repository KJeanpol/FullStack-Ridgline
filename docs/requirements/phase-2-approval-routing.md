# Phase 2 Requirements — Approval Routing

EAR format, same conventions as Phase 1. All 12 are tested (within the
12-test cap); `approval_routing.py` + `config/approval_rules.json`.

| ID | EAR statement | Source | Test |
|---|---|---|---|
| REQ-P2-001 | **Ubiquitous.** The router shall classify a quote as `specialist_only` when effective discount ≤ `specialist_only_max_discount_pct` AND net_total < `specialist_only_max_net_total` (both from config). | approval_rules.md table | `test_tier_specialist_only_when_low_discount_and_low_total` |
| REQ-P2-002 | **Unwanted behavior.** If effective discount exceeds the specialist cap (but not the VP cap), then the router shall classify the quote as `manager` tier. | approval_rules.md table | `test_tier_manager_when_discount_above_specialist_threshold` |
| REQ-P2-003 | **Unwanted behavior.** If net_total meets or exceeds `specialist_only_max_net_total`, then the router shall classify the quote as `manager` tier regardless of discount (the "or" clause). | approval_rules.md table | `test_tier_manager_when_net_total_at_or_above_threshold` |
| REQ-P2-004 | **Unwanted behavior.** If effective discount exceeds `vp_min_discount_pct`, then the router shall classify the quote as `vp` tier. | approval_rules.md table | `test_tier_vp_when_discount_above_manager_threshold` |
| REQ-P2-005 | **Ubiquitous.** For `manager` tier, the router shall select the regional manager whose region matches the customer's region. | approval_rules.md #7 | `test_approver_resolved_for_customer_region` |
| REQ-P2-006 | **Event-driven.** When the selected approver's out-of-office window covers the processing date, the router shall substitute their `backup_approver_id` (one hop, per the sample data). | approval_rules.md #7 | `test_backup_approver_used_when_primary_out_of_office` |
| REQ-P2-007 | **Ubiquitous.** For `vp` tier, the router shall select the approver with role `vp_sales`. | approval_rules.md table | `test_vp_resolved_for_vp_tier` |
| REQ-P2-008 | **Event-driven.** When a draft shares `rfq_id` and identical lines with a draft received within `duplicate_window_hours`, the router shall mark it `status: duplicate` with `duplicate_of` set to the original, and shall not create a second approval request. | approval_rules.md #11 | `test_duplicate_detected_same_rfq_and_lines_within_24h`, `test_different_lines_same_rfq_not_marked_duplicate` |
| REQ-P2-009 | **Unwanted behavior.** If a line's `extraction_confidence` is below `low_confidence_threshold`, then the router shall add a specialist review flag for that line. | approval_rules.md #8 | `test_low_confidence_line_flagged_for_specialist` |
| REQ-P2-010 | **Ubiquitous.** A duplicate draft shall still have `net_total`/`effective_discount_pct` computed and its flags carried forward, per the client's confirmation that duplicates are still priced. | Q&A round 2 | `test_duplicate_draft_still_prices_and_flags_with_no_approver` |
| REQ-P2-011 | **Ubiquitous.** A duplicate draft's flags shall include a note naming the original `draft_id`, in addition to the `duplicate_of` field. | Q&A round 2 | `test_duplicate_draft_still_prices_and_flags_with_no_approver` |
| REQ-P2-012 | **Ubiquitous.** All tier/confidence/duplicate thresholds shall be read from `config/approval_rules.json`, never hardcoded, so Ridgeline can change the policy without a code release. | Challenge.md Part 2 step 2 / Part 4 | `test_thresholds_are_config_driven_not_hardcoded` |

**Decision:** specialist review and manager/VP review are independent queue
entries (not a sequential gate) — a quote can need both at once; the
specialist's sign-off is mandatory regardless of the manager/VP's status.
This is encoded in Phase 3's `ReviewService`, not in this module: this
module only decides *who* is routed, not the order decisions happen in.
