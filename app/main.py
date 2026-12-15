"""Entrypoint: process the sample draft quotes end to end and write
outputs/routing_results.json, persisting state + audit trail along the way.

Run: python -m app.main
"""
from __future__ import annotations

import json
from pathlib import Path

from app import audit
from app.approval_routing import route_draft
from app.approval_rules_config import ApprovalRulesConfig
from app.clock import clock_from_settings
from app.config import Settings
from app.money import to_money, to_percent
from app.quote_processing import process_draft_pricing_and_stock
from app.reporting_db import ReportingDB
from app.stock_client import StockClient
from app.store import QuoteRecord, Store


def run() -> list[dict]:
    settings = Settings.load()
    clock = clock_from_settings(settings.processing_time)
    db = ReportingDB.load(settings.reporting_db_dir)
    config = ApprovalRulesConfig.load()
    stock_client = StockClient(
        base_url=settings.stock_api_url,
        timeout_seconds=settings.stock_api_timeout_seconds,
        max_retries=settings.stock_api_max_retries,
        backoff_base_seconds=settings.stock_api_backoff_base_seconds,
    )
    store = Store(settings.app_db_path)

    drafts = json.loads(settings.draft_quotes_path.read_text())["drafts"]
    today = clock.now().date()

    non_duplicate_so_far: list[dict] = []
    output: list[dict] = []

    for draft in drafts:
        pricing = process_draft_pricing_and_stock(draft, db, stock_client, clock)
        routing = route_draft(draft, pricing, db, today, config, non_duplicate_so_far)

        if routing.duplicate_of is None:
            non_duplicate_so_far.append(draft)

        net_total = to_money(routing.net_total)
        effective_discount_pct = to_percent(routing.effective_discount_pct)

        record = QuoteRecord(
            draft_id=routing.draft_id,
            rfq_id=draft["rfq_id"],
            customer_id=draft["customer_id"],
            prepared_by=draft["prepared_by"],
            status=routing.status,
            net_total=str(net_total),
            effective_discount_pct=str(effective_discount_pct),
            approver_id=routing.approver_id,
            duplicate_of=routing.duplicate_of,
            specialist_review_flags=[
                {"line": f.line, "reason": f.reason} for f in routing.specialist_review_flags
            ],
            specialist_decision=None,
            specialist_decided_by=None,
            approver_decision=(
                "not_required" if routing.status == "specialist_only" else None
            ),
            approver_decided_by=None,
            created_at=draft["created_at"],
        )
        store.upsert_quote(record)
        audit.record_action(
            store, clock, routing.draft_id, "system:pipeline", "quote_processed",
            before=None,
            after={"status": routing.status, "duplicate_of": routing.duplicate_of},
        )

        output.append(
            {
                "draft_id": routing.draft_id,
                "status": routing.status,
                "net_total": float(net_total),
                "effective_discount_pct": float(effective_discount_pct),
                "approver_id": routing.approver_id,
                "specialist_review_flags": [
                    {"line": f.line, "reason": f.reason}
                    for f in routing.specialist_review_flags
                ],
                "duplicate_of": routing.duplicate_of,
            }
        )

    settings.output_path.parent.mkdir(parents=True, exist_ok=True)
    settings.output_path.write_text(json.dumps(output, indent=2))

    stock_client.close()
    store.close()
    return output


if __name__ == "__main__":
    results = run()
    print(f"Wrote {len(results)} routing results.")
