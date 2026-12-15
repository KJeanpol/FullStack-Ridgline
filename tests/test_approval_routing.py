from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.approval_rules_config import ApprovalRulesConfig
from app.approval_routing import (
    Tier,
    detect_duplicate,
    determine_tier,
    resolve_approver_for_tier,
    route_draft,
)
from app.quote_processing import QuotePricingResult, ReviewFlag

TODAY = date(2026, 10, 12)


@pytest.fixture
def config():
    return ApprovalRulesConfig.load()


def _pricing(net_total: str, list_total: str, flags=None):
    """Bypass line-level detail: only raw_net_total/raw_list_total matter
    to the routing module, so build a QuotePricingResult with no lines and
    patch its totals via a tiny subclass-free trick: a fake with the same
    properties."""

    class _FakePricing:
        def __init__(self, nt, lt, fl):
            self.flags = fl or []
            self._nt = Decimal(nt)
            self._lt = Decimal(lt)

        @property
        def raw_net_total(self):
            return self._nt

        @property
        def raw_list_total(self):
            return self._lt

        @property
        def raw_effective_discount_pct(self):
            if self._lt == 0:
                return Decimal("0")
            return (Decimal("1") - (self._nt / self._lt)) * Decimal("100")

    return _FakePricing(net_total, list_total, flags)


def test_tier_specialist_only_when_low_discount_and_low_total(config):
    # Arrange: 10% effective discount, $1,000 net total.
    # Act
    tier = determine_tier(Decimal("10"), Decimal("1000"), config)
    # Assert
    assert tier is Tier.SPECIALIST_ONLY


def test_tier_manager_when_discount_above_specialist_threshold(config):
    # Arrange: 18% discount, well under $25k.
    tier = determine_tier(Decimal("18"), Decimal("1000"), config)
    assert tier is Tier.MANAGER


def test_tier_manager_when_net_total_at_or_above_threshold(config):
    # Arrange: only 5% discount, but net total is $25,000 (the "or" clause).
    tier = determine_tier(Decimal("5"), Decimal("25000"), config)
    assert tier is Tier.MANAGER


def test_tier_vp_when_discount_above_manager_threshold(config):
    tier = determine_tier(Decimal("30"), Decimal("1000"), config)
    assert tier is Tier.VP


def test_approver_resolved_for_customer_region(real_db, config):
    # Arrange: C1003 is in the West region -> Priya Nair (U01).
    customer = real_db.get_customer("C1003")
    # Act
    approver = resolve_approver_for_tier(Tier.MANAGER, customer, real_db, TODAY)
    # Assert
    assert approver.approver_id == "U01"


def test_backup_approver_used_when_primary_out_of_office(real_db, config):
    # Arrange: C1001/C1004/C1007/C1010 are Central -> Tom Becker (U02), who
    # is out 2026-10-12..16 in the sample data; backup is U04.
    customer = real_db.get_customer("C1001")
    # Act
    approver = resolve_approver_for_tier(Tier.MANAGER, customer, real_db, TODAY)
    # Assert
    assert approver.approver_id == "U04"


def test_vp_resolved_for_vp_tier(real_db, config):
    customer = real_db.get_customer("C1005")
    approver = resolve_approver_for_tier(Tier.VP, customer, real_db, TODAY)
    assert approver.approver_id == "U05"


def test_duplicate_detected_same_rfq_and_lines_within_24h(config):
    # Arrange: the real sample duplicate pair, DQ-24102 / DQ-24110.
    original = {
        "draft_id": "DQ-24102",
        "rfq_id": "RFQ-1010",
        "created_at": "2026-10-12T08:11:00-05:00",
        "lines": [
            {"part_number": "RL142504", "quantity": 3, "unit": "BX"},
            {"part_number": "RL153354", "quantity": 5, "unit": "BX"},
            {"part_number": "RL165909", "quantity": 4, "unit": "PK"},
        ],
    }
    resubmit = {
        "draft_id": "DQ-24110",
        "rfq_id": "RFQ-1010",
        "created_at": "2026-10-12T09:25:00-05:00",
        "lines": original["lines"],
    }
    # Act
    duplicate_of = detect_duplicate(resubmit, [original], config)
    # Assert
    assert duplicate_of == "DQ-24102"


def test_different_lines_same_rfq_not_marked_duplicate(config):
    # Arrange: same rfq_id, but the lines differ -> not a duplicate.
    original = {
        "draft_id": "DQ-A",
        "rfq_id": "RFQ-SAME",
        "created_at": "2026-10-12T08:00:00-05:00",
        "lines": [{"part_number": "RL1", "quantity": 1, "unit": "EA"}],
    }
    other = {
        "draft_id": "DQ-B",
        "rfq_id": "RFQ-SAME",
        "created_at": "2026-10-12T08:30:00-05:00",
        "lines": [{"part_number": "RL2", "quantity": 1, "unit": "EA"}],
    }
    # Act
    duplicate_of = detect_duplicate(other, [original], config)
    # Assert
    assert duplicate_of is None


def test_low_confidence_line_flagged_for_specialist(real_db, config):
    # Arrange: a draft with one low-confidence line (sample DQ-24105 line 3).
    draft = {
        "draft_id": "DQ-X",
        "rfq_id": "RFQ-X",
        "customer_id": "C1004",
        "created_at": "2026-10-12T08:41:00-05:00",
        "prepared_by": "S02",
        "lines": [
            {"line": 1, "part_number": "RL104165", "quantity": 1, "unit": "EA",
             "extraction_confidence": 0.97},
            {"line": 2, "part_number": "RL195561", "quantity": 1, "unit": "CS",
             "extraction_confidence": 0.62},
        ],
    }
    pricing = _pricing("100", "100")
    # Act
    result = route_draft(draft, pricing, real_db, TODAY, config, [])
    # Assert
    assert any(
        f.line == 2 and "confidence" in f.reason for f in result.specialist_review_flags
    )


def test_duplicate_draft_still_prices_and_flags_with_no_approver(real_db, config):
    # Arrange: a high-value draft that would normally route to a manager,
    # but it is a duplicate of a prior draft received minutes earlier.
    draft = {
        "draft_id": "DQ-DUP",
        "rfq_id": "RFQ-DUP",
        "customer_id": "C1001",
        "created_at": "2026-10-12T09:00:00-05:00",
        "prepared_by": "S01",
        "lines": [
            {"line": 1, "part_number": "RL109071", "quantity": 1, "unit": "EA",
             "extraction_confidence": 0.97},
        ],
    }
    prior = {
        "draft_id": "DQ-ORIG",
        "rfq_id": "RFQ-DUP",
        "created_at": "2026-10-12T08:00:00-05:00",
        "lines": draft["lines"],
    }
    pricing = _pricing("30000", "35000")  # would be approver_required if routed

    # Act
    result = route_draft(draft, pricing, real_db, TODAY, config, [prior])

    # Assert: still priced (net_total/effective_discount computed), but no
    # approver and status is duplicate, with a flag pointing at the original.
    assert result.status == "duplicate"
    assert result.approver_id is None
    assert result.net_total == Decimal("30000")
    assert result.duplicate_of == "DQ-ORIG"
    assert any("duplicate of DQ-ORIG" in f.reason for f in result.specialist_review_flags)


def test_thresholds_are_config_driven_not_hardcoded(tmp_path):
    # Arrange: a config with a much lower specialist threshold than the
    # shipped default, proving the tier boundaries come from the file, not
    # from a hardcoded constant.
    custom = tmp_path / "custom_rules.json"
    custom.write_text(
        '{"specialist_only_max_discount_pct": 1, "specialist_only_max_net_total": 100,'
        '"vp_min_discount_pct": 2, "low_confidence_threshold": 0.85,'
        '"stale_stock_hours": 24, "stale_export_hours": 36, "duplicate_window_hours": 24}'
    )
    custom_config = ApprovalRulesConfig.load(custom)

    # Act: a discount that would be specialist_only under the default config
    # (10% < 15% default) is now VP tier (10% > 2% vp threshold).
    tier = determine_tier(Decimal("10"), Decimal("50"), custom_config)

    # Assert
    assert tier is Tier.VP
