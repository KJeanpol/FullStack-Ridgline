# Demo script

Step-by-step commands for recording the Part 5 demo (~5 minutes): run the
service on the sample drafts, show specialist-only vs. manager/VP-routed
quotes, and show the one decision that matters most (see README's Approach).

## 0. One-time setup

```bash
cd ridgeline-quote-approvals   # repo root
python3 -m venv .venv
source .venv/bin/activate
pip install httpx pytest python-dotenv
```

## 1. Start the mock stock API

In its own terminal, left running for the whole demo:

```bash
source .venv/bin/activate
MOCK_FAILURE_RATE=0 python data-pack_platform/mock_stock_api.py
```

`MOCK_FAILURE_RATE=0` makes the demo run deterministic. To *show* the retry
behavior live instead, use the default (`MOCK_FAILURE_RATE=0.1`, or set it
higher) and point at `python -m pytest tests/test_stock_client.py -v` for
the fast, repeatable proof instead of hoping a live call fails on camera.

## 2. Run the full test suite (all 4 phases)

```bash
python -m pytest tests/ -v
```

Expect `43 passed`. Call out, while scrolling: one test per approval tier
(`test_tier_specialist_only_...`, `test_tier_manager_...`, `test_tier_vp_...`),
the backup approver (`test_backup_approver_used_when_primary_out_of_office`),
and the duplicate (`test_duplicate_detected_same_rfq_and_lines_within_24h`).

## 3. Process the 10 sample drafts

```bash
STOCK_API_URL=http://localhost:8080 \
PROCESSING_TIME="2026-10-12T09:30:00-05:00" \
python -m app.main
```

Then open `outputs/routing_results.json` and narrate a few entries:

- `DQ-24101` → `specialist_only`, no flags — the simple case.
- `DQ-24103` → `approver_required`, `approver_id: U05` (VP, discount >25%),
  with a flag for `RL120374` ("stock not found") — show the flag doesn't
  change the routing logic, it's informational for the specialist/approver.
- `DQ-24106` → `approver_required`, `approver_id: U04` — routed to the
  Central backup because `U02` (the Central regional manager) is out of
  office on the processing date (`approvers.csv`).
- `DQ-24108` → `specialist_only` despite a flag ("out of stock in all
  warehouses" for `RL110322`) — **this is the one decision that matters
  most**: a flag never escalates the tier by itself.
- `DQ-24110` → `status: duplicate`, `duplicate_of: DQ-24102`, still fully
  priced, with a flag naming the original.

## 4. Review & Approve API

In a third terminal:

```bash
source .venv/bin/activate
STOCK_API_URL=http://localhost:8080 PROCESSING_TIME="2026-10-12T09:30:00-05:00" \
API_PORT=8090 python -m app.api
```

Demo calls:

```bash
# Specialist S02's queue (excludes anything S02 prepared, and all duplicates)
curl -s -H "X-User-Id: S02" http://localhost:8090/quotes | python -m json.tool

# S02 approves a specialist_only quote -> fully approved after this alone
curl -s -X POST -H "X-User-Id: S02" http://localhost:8090/quotes/DQ-24101/approve

# S01 tries to approve a quote they prepared -> 403 (separation of duties)
curl -s -X POST -H "X-User-Id: S01" http://localhost:8090/quotes/DQ-24105/approve

# The routed backup approver (U04) approves an approver_required quote
curl -s -X POST -H "X-User-Id: U04" http://localhost:8090/quotes/DQ-24106/approve

# A non-routed manager is denied -> 403
curl -s -X POST -H "X-User-Id: U01" http://localhost:8090/quotes/DQ-24106/approve
```

## 5. Show the audit trail

```bash
python - <<'PY'
from app.audit import get_trail
from app.store import Store
store = Store("outputs/app.db")
for entry in get_trail(store, "DQ-24106"):
    print(entry)
PY
```

Point out: who, what, when, and before/after on every row — including the
automated `quote_processed` entry the pipeline itself wrote in step 3.

## 6. Production diagram

Open `docs/aws-production-architecture.drawio` in
[diagrams.net](https://app.diagrams.net) (File → Open), or show the Mermaid
diagram in README.md's Production section. Narrate: EC2 hosts this exact
code; DynamoDB and AppConfig are the production swap-ins for SQLite and
`config/approval_rules.json`; PrivateLink is the only path to SAP/the real
stock API, and it's read-only.

## Before zipping for submission

- `outputs/routing_results.json` exists and has exactly 10 entries, in the
  order of `draft_quotes.json`.
- `.chat-history/log.md` is included.
- `.env.example` is included; `.env` (if you created one locally) is not.
- `README.md` has the exact required headings (already satisfied).
