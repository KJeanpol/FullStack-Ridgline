# Ridgeline Quote Approvals

## Repository

`<add the public GitHub repository URL here after pushing>`

## How to Run

```bash
# 1. Setup
python3 -m venv .venv
source .venv/bin/activate
pip install httpx pytest python-dotenv

# 2. Start the mock stock API (separate terminal)
python data-pack_platform/mock_stock_api.py
# Defaults: http://localhost:8080, 10% failure rate, 150ms latency.
# Use MOCK_FAILURE_RATE=0 for a deterministic demo run.

# 3. Process the 10 sample draft quotes -> outputs/routing_results.json
STOCK_API_URL=http://localhost:8080 \
PROCESSING_TIME="2026-10-12T09:30:00-05:00" \
python -m app.main

# 4. Run the tests (43 tests across all 4 phases)
python -m pytest tests/ -v

# 5. (Optional) run the Review & Approve API for the demo
STOCK_API_URL=http://localhost:8080 API_PORT=8090 python -m app.api
# then, in another terminal:
curl -H "X-User-Id: S02" http://localhost:8090/quotes
curl -X POST -H "X-User-Id: S02" http://localhost:8090/quotes/DQ-24101/approve
```

Environment variables are documented in `.env.example` (names only, no
values committed). `PROCESSING_TIME` pins the clock to the challenge's fixed
instant (Monday Oct 12 2026, 09:30 Central) for a reproducible demo; unset it
in production to use the real system clock.

## Approach

**Pricing (Phase 1, `app/pricing.py` + `app/quote_processing.py`):** for
each line, use the customer's contract price if one exists and is valid
today, else the list price. An *expired* contract price is never used for
the calculation but is still recorded on the line (price + expiry date) so
there's a trace of it. `net_total` sums each line's
`resolved_price × qty × (1 − proposed_discount_pct/100)`; `effective_discount_pct`
compares that to the undiscounted list-price total, so contract savings
themselves count toward the effective discount, not just the proposed
discount.

**Stock checks (Phase 1, `app/stock_client.py`):** an `httpx` client calls
the stock API per part number with a timeout and exponential backoff retry.
Exhausted retries mark the line `stock unavailable after retries` — never
blocked, never guessed. A successful response that's `>24h` old, not found,
or short of the requested quantity (including fully depleted) each produce
a distinct specialist review flag.

**Approval routing (Phase 2, `app/approval_routing.py` +
`config/approval_rules.json`):** tier thresholds, the low-confidence
cutoff, and the staleness/duplicate windows all live in
`config/approval_rules.json` — not in code — so Ridgeline can change the
policy without a release. The regional manager is chosen by the customer's
region, the VP by role; either is swapped for their `backup_approver_id`
when out of office. A draft sharing `rfq_id` and identical lines with one
received in the last 24h is marked `duplicate` — still fully priced and
flagged, but with no approver and no second approval request.

**Review & approve (Phase 3, `app/review_service.py` + `app/api.py`):**
specialist sign-off and manager/VP sign-off are independent decisions, not
a sequential gate — a `specialist_only` quote is done once the specialist
approves; an `approver_required` quote needs both. Any of the three
specialists may sign off except the one who prepared the draft
(separation of duties); only the exact routed approver (post-backup) may
give the manager/VP decision. RBAC is a `X-User-Id` header, as the
challenge allows. The HTTP layer is a thin stdlib wrapper (no framework,
same style as the provided `mock_stock_api.py`); the business logic and
RBAC are unit-tested directly against `ReviewService`, not through HTTP.

**Audit (Phase 4, `app/audit.py` + `app/store.py`):** every pipeline action
and every human decision writes an append-only row to SQLite — actor,
action, timestamp, and the before/after of the decision fields that
changed. Nothing is ever updated or deleted from that table.

**Stubbed, and why:**
- *Editing a quote* — not built. An edit would re-run pricing/stock and
  routing for that draft, audit the before/after of every changed field,
  and reset both decisions to `None` since a changed quote needs fresh
  sign-off.
- *Preventing a double-approval race across processes* — `ReviewService`
  already refuses a second decision once one is recorded, which closes the
  race for this single-process exercise; a real deployment would use a
  conditional write (`UPDATE ... WHERE decision IS NULL`, or a DynamoDB
  conditional expression) to close it under concurrency too.
- *Real authentication* — `X-User-Id` stands in for a verified identity
  claim from a real auth layer (see Production).

**The one decision that matters most:** a quote's review flags (low
confidence, stale/missing stock, expired contract) never escalate its
approval tier by themselves. A low-value, low-discount quote with a stock
problem still only needs the specialist — the specialist is the one
scrutinizing the flag, not a manager. Getting this backwards would route
far more volume to managers/VPs than the policy intends, undermining the
whole point of the project (quotes waiting hours for an approver who
didn't need to be involved).

## Reliability

- **Stock API retries:** timeout + exponential backoff (`backoff_base × 2^attempt`),
  capped at `STOCK_API_MAX_RETRIES` (default 3), on both `503` responses and
  transport-level failures. Exhausted retries flag the line, never block the
  quote and never fabricate a stock number.
- **Stale or unavailable data:** a stock reading `>24h` old, or a reporting
  export `>36h` old, is flagged for the specialist rather than trusted
  silently (REQ-P1-010/011). A part missing from the stock API entirely is
  flagged distinctly from one that's merely depleted.
- **Duplicates:** same `rfq_id` + identical lines within 24h →
  `status: duplicate`, `duplicate_of` set, no second approval request — but
  still priced, so the record is complete.
- **Roles:** `X-User-Id` header checked against `approvers.csv`'s role; a
  specialist pool is interchangeable except for self-approval; manager/VP
  approval requires the exact routed (post-backup) ID. Production would
  replace the header with a verified claim from real auth (Cognito/IAM).
- **Tests:** 43 tests across the 4 phases (`python -m pytest tests/ -v`),
  with at least one test per approval tier (`specialist_only`, `manager`,
  `vp`), the backup approver, and a duplicate — see
  `docs/requirements/phase-2-approval-routing.md` for the full EAR-format
  requirement-to-test mapping, and `docs/requirements/phase-*.md` for the
  other phases.

## Production

```mermaid
flowchart LR
    Users["Specialists / Managers / VP"] --> WAF[AWS WAF] --> APIGW[API Gateway] --> EC2
    Cognito["Cognito / IAM auth"] --- APIGW
    Extraction["Extraction service"] --> SQS[(SQS draft-quotes-queue)] --> EC2
    SQS -.dead letters.-> DLQ[(SQS DLQ)]
    EC2["EC2 Auto Scaling Group\n(this service, unchanged)"] --> LambdaStock["Lambda: stock-check worker"]
    LambdaStock --> PrivateLink["PrivateLink / Transit Gateway"]
    PrivateLink --> StockAPI["Ridgeline Stock API (on-prem)"]
    PrivateLink -. read-only nightly export .-> SAP["SAP (on-prem, system of record)"]
    EC2 --> AppConfig["AWS AppConfig\napproval_rules config profile"]
    EC2 --> Secrets["Secrets Manager"]
    EC2 --> DynamoDB[("DynamoDB\nquotes + audit_log")]
    EC2 --> S3[("S3\nexports / routing_results archive")]
    EventBridge["EventBridge\nnightly export trigger"] --> S3
    DynamoDB --> SNS["SNS: notify routed approver"] --> Users
    EC2 --> CloudWatch["CloudWatch metrics & alarms"]
```

- **Deployment / SAP boundary:** the app built here runs unchanged on an
  EC2 Auto Scaling Group behind API Gateway. It reaches Ridgeline's on-prem
  stock API and the nightly SAP export over PrivateLink/Transit Gateway; it
  never opens a connection to SAP itself, and never gets write IAM
  permissions on the export bucket. The reporting export lands in S3 (still
  read-only to this service); our own quotes/audit store is DynamoDB,
  entirely separate from SAP and from the reporting data.
- **Monitoring:** draft-to-approval time (p50/p90, the discovery metric
  this project targets), stock API error/retry rate, specialist/manager
  queue depth and age, duplicate rate, audit-write failures, API 5xx rate,
  and CloudWatch alarms on each with EventBridge-scheduled SLA-breach checks
  (e.g. any quote older than the 4–6h baseline this project is meant to fix).
- **Changing approval rules without a release:** `config/approval_rules.json`
  becomes an AWS AppConfig configuration profile; the service reads it
  through the AppConfig Lambda/agent extension (cached, so a config outage
  doesn't take down pricing). A rule change is an AppConfig deployment with
  a canary percentage and automatic rollback on a CloudWatch alarm, not a
  code deploy.
- **With two more weeks:** real ingestion of the nightly SAP export (vs.
  static CSVs) via the S3/EventBridge path above; the quote-edit-and-reroute
  flow; conditional writes on DynamoDB to close the double-approval race
  under real concurrency; real auth (Cognito/IAM) replacing the
  `X-User-Id` header; batched/concurrent stock lookups instead of one call
  per line; the monitoring/alerting above wired up for real; and a minimal
  UI for the specialist/manager queues.

Supplementary diagrams (draw.io, opened in diagrams.net):
`docs/architecture.drawio` (module/data-flow architecture),
`docs/flow.drawio` (quote-to-approval decision flow), and
`docs/aws-production-architecture.drawio` (the AWS diagram above, in
draw.io form with more detail — KMS, X-Ray, DLQ).
