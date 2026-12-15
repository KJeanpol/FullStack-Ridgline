# Phase 1 Requirements — Pricing and Stock

Format: [EAR (Easy Approach to Requirements Syntax)](https://www.iiba.org) patterns —
Ubiquitous ("The `<system>` shall..."), Event-driven ("When..."), State-driven
("While..."), Unwanted behavior ("If..., then..."), Optional ("Where...").

Each requirement has an ID, its source (rule / file), the EAR statement, and the
test that proves it. `Status: TODO` means no test exists yet — tracked in
`TODO.md`, not silently skipped.

| ID | Source | Status |
|---|---|---|
| REQ-P1-001 | approval_rules.md #3 | Tested |
| REQ-P1-002 | approval_rules.md #4 | Tested |
| REQ-P1-003 | approval_rules.md #3 | Tested |
| REQ-P1-004 | approval_rules.md #5 | Tested |
| REQ-P1-005 | approval_rules.md #6 | Tested |
| REQ-P1-006 | approval_rules.md #6 | Tested |
| REQ-P1-007 | product.md steering (Decimal/rounding) | Tested |
| REQ-P1-008 | stock_api.md | Tested |
| REQ-P1-009 | approval_rules.md #9 (not found) | Tested |
| REQ-P1-010 | approval_rules.md #10 (stale reading) | Tested |
| REQ-P1-011 | approval_rules.md #10 (stale export) | Tested |
| REQ-P1-012 | approval_rules.md #9 (insufficient, partial) | Tested |
| REQ-P1-013 | approval_rules.md #9 (out of stock everywhere) | Tested |
| REQ-P1-014 | Challenge.md constraints (no SAP/DB writes) | Verified by design review, not pytest |

---

### REQ-P1-001 — Contract price when valid
**Ubiquitous.** The pricing engine shall resolve a line's unit price using the
customer's contract price when a contract price row exists for that
`(customer_id, part_number)` and `valid_from <= processing_date <= valid_to`.
**Test:** `test_contract_price_used_when_valid`

### REQ-P1-002 — Expired contract price recorded, not used
**Unwanted behavior.** If a contract price row exists for the customer and
part but `valid_to` is before the processing date, then the pricing engine
shall use the list price for that line's calculation, and shall still record
the expired contract price and its expiry date on the line (per your answer:
"it should be calculated and marked somehow as it has been expired").
**Test:** `test_expired_contract_falls_back_to_list_and_is_recorded`

### REQ-P1-003 — List price when no contract exists
**Ubiquitous.** Where no contract price row exists for the customer and part,
the pricing engine shall use the product's list price.
**Test:** `test_standard_tier_uses_list_price`

### REQ-P1-004 — Line net amount
**Ubiquitous.** The pricing engine shall compute each line's net amount as
`resolved_unit_price * quantity * (1 - proposed_discount_pct/100)`.
**Test:** `test_line_net_applies_discount`

### REQ-P1-005 — Quote-level totals
**Ubiquitous.** The pricing engine shall compute `net_total` as the sum of all
line net amounts, and `list_total` as the sum of `list_price * quantity`
across all lines (undiscounted), both in full-precision Decimal before any
rounding.
**Test:** `test_effective_discount_multiline` (exercises both totals)

### REQ-P1-006 — Effective discount percentage
**Ubiquitous.** The pricing engine shall compute
`effective_discount_pct = 1 - (net_total / list_total)`, expressed as a
percentage (confirmed formula, per your answer to Q1 in the prior round).
**Test:** `test_effective_discount_multiline`

### REQ-P1-007 — Rounding at the edge only
**Ubiquitous.** The system shall round `net_total` and `effective_discount_pct`
to 2 decimal places using ROUND_HALF_UP, applied once at output time; all
intermediate arithmetic shall remain full-precision Decimal.
**Test:** `test_money_rounding_half_up`

### REQ-P1-008 — Stock reading recorded on success
**Event-driven.** When the stock API returns a successful response for a part
number, the stock-check module shall record the per-warehouse quantities and
the `as_of` timestamp for that line.
**Test:** `test_stock_found_fresh_sufficient_no_flag`

### REQ-P1-009 — Part not found in stock API
**Unwanted behavior.** If the stock API returns 404 (or omits the part from a
batch response) for a line's part number, then the system shall add a
specialist review flag for that line stating stock could not be found.
**Test:** `test_stock_not_found_flagged` (sample case: `RL120374` in `DQ-24103`)

### REQ-P1-010 — Stale stock reading
**Unwanted behavior.** If a line's stock `as_of` timestamp is more than 24
hours before the processing time, then the system shall add a specialist
review flag for that line stating the stock reading is stale.
**Test:** `test_stock_stale_flagged` (sample case: `RL107944`, 49.5h old)

### REQ-P1-011 — Stale reporting export
**Unwanted behavior.** If `export_metadata.exported_at` is more than 36 hours
before the processing time, then the system shall add a whole-quote
specialist review flag (`line: null`) stating pricing data must be confirmed.
**Test:** `test_stale_export_flags_whole_quote` (synthetic `ExportMetadata`;
the real sample export is 31.5h old, under threshold, so this path needs a
constructed fixture rather than the sample data).

### REQ-P1-012 — Partial insufficient stock
**Unwanted behavior.** If a line's requested quantity exceeds the sum of
stock across all warehouses, and that sum is greater than zero, then the
system shall add a specialist review flag for that line stating stock is
insufficient (per your answer: "insufficient stock should be flagged, so we
can be aware that we are running out of stock").
**Test:** `test_stock_shortfall_flagged[...insufficient stock]` — synthetic
fixture (no sample draft line actually exceeds available stock while some
stock remains at that part).

### REQ-P1-013 — Out of stock in every warehouse
**Unwanted behavior.** If a line's part is found in the stock API but every
warehouse quantity is zero, then the system shall add a specialist review
flag for that line stating the part is out of stock in all warehouses. This
is distinct from REQ-P1-009 (not found) and REQ-P1-012 (partial shortfall).
**Test:** `test_stock_shortfall_flagged[...out of stock in all warehouses]`
(parametrized alongside REQ-P1-012, since both share the "quantity exceeds
total stock" mechanism; sample case is `RL110322` in `DQ-24108` line 1).

### REQ-P1-014 — No writes to SAP or the reporting database
**Ubiquitous.** The system shall never write to SAP and shall never write to
the reporting database; `reporting_db.py` shall expose read-only access only.
**Verification:** design/code review (no mutating methods on the loader), not
a pytest case — this is a structural constraint, not a computable behavior.
