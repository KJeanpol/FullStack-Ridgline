"""Single job: load the configurable approval policy (thresholds only).

This is the "configurable rules" artifact the challenge asks for (Part 2
step 2) and the thing Ridgeline would change via AppConfig in production
without a code release (see docs/decisions/04-production.md).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = _REPO_ROOT / "config" / "approval_rules.json"


@dataclass(frozen=True)
class ApprovalRulesConfig:
    specialist_only_max_discount_pct: float
    specialist_only_max_net_total: float
    vp_min_discount_pct: float
    low_confidence_threshold: float
    stale_stock_hours: int
    stale_export_hours: int
    duplicate_window_hours: int

    @staticmethod
    def load(path: Path = DEFAULT_CONFIG_PATH) -> "ApprovalRulesConfig":
        data = json.loads(Path(path).read_text())
        return ApprovalRulesConfig(
            specialist_only_max_discount_pct=data["specialist_only_max_discount_pct"],
            specialist_only_max_net_total=data["specialist_only_max_net_total"],
            vp_min_discount_pct=data["vp_min_discount_pct"],
            low_confidence_threshold=data["low_confidence_threshold"],
            stale_stock_hours=data["stale_stock_hours"],
            stale_export_hours=data["stale_export_hours"],
            duplicate_window_hours=data["duplicate_window_hours"],
        )
