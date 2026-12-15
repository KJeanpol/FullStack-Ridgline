"""Single job: Phase 3 - review & approve business logic (RBAC included).

A thin HTTP layer (api.py) wraps this; tests target this module directly so
the RBAC rules are verified without needing a socket.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Optional

from app import audit
from app.clock import Clock
from app.reporting_db import ReportingDB
from app.store import QuoteRecord, Store


class QuoteNotFound(Exception):
    pass


class NotAuthorized(Exception):
    pass


class InvalidTransition(Exception):
    pass


class ReviewService:
    def __init__(self, store: Store, db: ReportingDB, clock: Clock):
        self._store = store
        self._db = db
        self._clock = clock

    def _role_of(self, user_id: str) -> Optional[str]:
        approver = self._db.get_approver(user_id)
        return approver.role if approver else None

    def _require_quote(self, draft_id: str) -> QuoteRecord:
        quote = self._store.get_quote(draft_id)
        if quote is None:
            raise QuoteNotFound(draft_id)
        return quote

    def list_pending_for(self, user_id: str) -> list[QuoteRecord]:
        """REQ-P3: duplicates never appear; each role sees only its own queue."""
        role = self._role_of(user_id)
        quotes = [q for q in self._store.list_quotes() if q.status != "duplicate"]
        if role == "quote_specialist":
            return [
                q
                for q in quotes
                if q.specialist_decision is None and q.prepared_by != user_id
            ]
        if role in ("regional_manager", "vp_sales", "sales_operations_director"):
            return [
                q
                for q in quotes
                if q.status == "approver_required"
                and q.approver_id == user_id
                and q.approver_decision is None
            ]
        return []

    def approve(self, draft_id: str, user_id: str) -> QuoteRecord:
        return self._decide(draft_id, user_id, "approved")

    def reject(self, draft_id: str, user_id: str) -> QuoteRecord:
        return self._decide(draft_id, user_id, "rejected")

    def _decide(self, draft_id: str, user_id: str, decision: str) -> QuoteRecord:
        quote = self._require_quote(draft_id)
        if quote.status == "duplicate":
            raise InvalidTransition(f"{draft_id} is a duplicate; nothing to decide")
        if quote.specialist_decision == "rejected" or quote.approver_decision == "rejected":
            raise InvalidTransition(f"{draft_id} was already rejected; no further action")

        role = self._role_of(user_id)
        before = {
            "specialist_decision": quote.specialist_decision,
            "approver_decision": quote.approver_decision,
        }
        acted_as: Optional[str] = None

        if role == "quote_specialist":
            if user_id == quote.prepared_by:
                raise NotAuthorized(
                    f"{user_id} prepared {draft_id} and cannot also approve it"
                )
            if quote.specialist_decision is not None:
                raise InvalidTransition(f"{draft_id} specialist decision already recorded")
            quote = replace(
                quote, specialist_decision=decision, specialist_decided_by=user_id
            )
            acted_as = "specialist"
        elif (
            quote.status == "approver_required"
            and quote.approver_id == user_id
            and quote.approver_decision is None
        ):
            quote = replace(
                quote, approver_decision=decision, approver_decided_by=user_id
            )
            acted_as = "approver"
        else:
            raise NotAuthorized(f"{user_id} is not authorized to act on {draft_id}")

        self._store.upsert_quote(quote)
        after = {
            "specialist_decision": quote.specialist_decision,
            "approver_decision": quote.approver_decision,
        }
        audit.record_action(
            self._store,
            self._clock,
            draft_id,
            user_id,
            action=f"{acted_as}_{decision}",
            before=before,
            after=after,
        )
        return quote

    def is_fully_approved(self, quote: QuoteRecord) -> bool:
        specialist_ok = quote.specialist_decision == "approved"
        approver_ok = quote.approver_decision in ("approved", "not_required")
        return specialist_ok and approver_ok
