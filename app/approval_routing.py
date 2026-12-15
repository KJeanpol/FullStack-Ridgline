"""Single job: Phase 2 orchestration - approval routing for one draft quote.

Combines Phase 1's pricing/stock result with the configurable approval
policy (approval_rules.json) to decide: which tier applies, who the routed
approver is (with backup substitution), whether low-confidence lines force
a specialist flag, and whether this draft is a duplicate of a recent one.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Optional

from app.approval_rules_config import ApprovalRulesConfig
from app.quote_processing import QuotePricingResult, ReviewFlag
from app.reporting_db import Approver, Customer, ReportingDB


class Tier(str, Enum):
    SPECIALIST_ONLY = "specialist_only"
    MANAGER = "manager"
    VP = "vp"


@dataclass
class RoutingResult:
    draft_id: str
    status: str  # "specialist_only" | "approver_required" | "duplicate"
    net_total: Decimal
    effective_discount_pct: Decimal
    approver_id: Optional[str]
    specialist_review_flags: list[ReviewFlag]
    duplicate_of: Optional[str]
    tier: Optional[Tier] = None  # None when duplicate


def determine_tier(
    effective_discount_pct: Decimal, net_total: Decimal, config: ApprovalRulesConfig
) -> Tier:
    """REQ-P2-001..004: tiers are driven entirely by config, not hardcoded."""
    vp_threshold = Decimal(str(config.vp_min_discount_pct))
    specialist_discount_cap = Decimal(str(config.specialist_only_max_discount_pct))
    specialist_total_cap = Decimal(str(config.specialist_only_max_net_total))

    if effective_discount_pct > vp_threshold:
        return Tier.VP
    if (
        effective_discount_pct <= specialist_discount_cap
        and net_total < specialist_total_cap
    ):
        return Tier.SPECIALIST_ONLY
    return Tier.MANAGER


def _effective_approver(approver: Approver, db: ReportingDB, today) -> Approver:
    """REQ-P2-006: one backup hop when the primary approver is out."""
    if approver.is_out_on(today) and approver.backup_approver_id:
        backup = db.get_approver(approver.backup_approver_id)
        if backup is not None:
            return backup
    return approver


def resolve_approver_for_tier(
    tier: Tier, customer: Customer, db: ReportingDB, today
) -> Optional[Approver]:
    """REQ-P2-005/007: regional manager or VP, with backup applied."""
    if tier is Tier.SPECIALIST_ONLY:
        return None
    if tier is Tier.VP:
        candidates = [a for a in db.all_approvers() if a.role == "vp_sales"]
    else:
        candidates = [
            a
            for a in db.all_approvers()
            if a.role == "regional_manager" and a.region == customer.region
        ]
    if not candidates:
        return None
    return _effective_approver(candidates[0], db, today)


def lines_match(a_lines: list[dict], b_lines: list[dict]) -> bool:
    """Same part/quantity/unit per line, order-independent."""
    key = lambda ls: sorted(
        (l["part_number"], l["quantity"], l["unit"]) for l in ls
    )
    return key(a_lines) == key(b_lines)


def detect_duplicate(
    draft: dict, prior_drafts: list[dict], config: ApprovalRulesConfig
) -> Optional[str]:
    """REQ-P2-008: same rfq_id + same lines, received within the window."""
    from datetime import datetime

    this_created = datetime.fromisoformat(draft["created_at"])
    window_hours = config.duplicate_window_hours
    for other in prior_drafts:
        if other["rfq_id"] != draft["rfq_id"]:
            continue
        if not lines_match(draft["lines"], other["lines"]):
            continue
        other_created = datetime.fromisoformat(other["created_at"])
        age_hours = abs((this_created - other_created).total_seconds()) / 3600
        if age_hours <= window_hours:
            return other["draft_id"]
    return None


def route_draft(
    draft: dict,
    pricing: QuotePricingResult,
    db: ReportingDB,
    today,
    config: ApprovalRulesConfig,
    prior_non_duplicate_drafts: list[dict],
) -> RoutingResult:
    flags = list(pricing.flags)

    # REQ-P2-009: low-confidence lines always go to the specialist first.
    for raw_line in draft["lines"]:
        if raw_line["extraction_confidence"] < config.low_confidence_threshold:
            flags.append(
                ReviewFlag(
                    line=raw_line["line"],
                    reason=f"extraction confidence {raw_line['extraction_confidence']:.2f}",
                )
            )

    duplicate_of = detect_duplicate(draft, prior_non_duplicate_drafts, config)
    net_total = pricing.raw_net_total
    effective_discount_pct = pricing.raw_effective_discount_pct

    if duplicate_of is not None:
        # REQ-P2-010/011: still priced and flagged, but no approval request.
        flags.append(
            ReviewFlag(line=None, reason=f"duplicate of {duplicate_of}")
        )
        return RoutingResult(
            draft_id=draft["draft_id"],
            status="duplicate",
            net_total=net_total,
            effective_discount_pct=effective_discount_pct,
            approver_id=None,
            specialist_review_flags=flags,
            duplicate_of=duplicate_of,
            tier=None,
        )

    customer = db.get_customer(draft["customer_id"])
    tier = determine_tier(effective_discount_pct, net_total, config)
    approver = resolve_approver_for_tier(tier, customer, db, today)

    status = "specialist_only" if tier is Tier.SPECIALIST_ONLY else "approver_required"

    return RoutingResult(
        draft_id=draft["draft_id"],
        status=status,
        net_total=net_total,
        effective_discount_pct=effective_discount_pct,
        approver_id=approver.approver_id if approver else None,
        specialist_review_flags=flags,
        duplicate_of=None,
        tier=tier,
    )
