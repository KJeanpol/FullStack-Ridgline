import pytest

from app.review_service import InvalidTransition, NotAuthorized, ReviewService
from app.store import QuoteRecord, Store


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "test.db")
    yield s
    s.close()


@pytest.fixture
def service(store, real_db, processing_clock):
    return ReviewService(store, real_db, processing_clock)


def _seed(store, **overrides):
    defaults = dict(
        draft_id="DQ-1",
        rfq_id="RFQ-1",
        customer_id="C1001",
        prepared_by="S01",
        status="approver_required",
        net_total="30000.00",
        effective_discount_pct="20.00",
        approver_id="U04",  # Central manager U02 is out -> backup U04
        duplicate_of=None,
        specialist_review_flags=[],
        specialist_decision=None,
        specialist_decided_by=None,
        approver_decision=None,
        approver_decided_by=None,
        created_at="2026-10-12T08:00:00-05:00",
    )
    defaults.update(overrides)
    store.upsert_quote(QuoteRecord(**defaults))


def test_specialist_can_approve_quote_not_prepared_by_self(service, store):
    # Arrange
    _seed(store, prepared_by="S01")
    # Act
    quote = service.approve("DQ-1", "S02")
    # Assert
    assert quote.specialist_decision == "approved"
    assert quote.specialist_decided_by == "S02"


def test_specialist_blocked_from_approving_own_prepared_quote(service, store):
    # Arrange
    _seed(store, prepared_by="S01")
    # Act / Assert
    with pytest.raises(NotAuthorized):
        service.approve("DQ-1", "S01")


def test_any_of_three_specialists_can_approve_interchangeable_pool(service, store):
    # Arrange: three separate quotes, each prepared by a different specialist.
    for i, preparer in enumerate(["S01", "S02", "S03"], start=1):
        _seed(store, draft_id=f"DQ-{i}", prepared_by=preparer)
    # Act: S03 approves S01's quote, S01 approves S02's, S02 approves S03's.
    r1 = service.approve("DQ-1", "S03")
    r2 = service.approve("DQ-2", "S01")
    r3 = service.approve("DQ-3", "S02")
    # Assert
    assert {r1.specialist_decision, r2.specialist_decision, r3.specialist_decision} == {
        "approved"
    }


def test_manager_can_approve_when_routed_approver_id_matches(service, store):
    # Arrange: approver_id is U04 (the Central backup), per _seed defaults.
    _seed(store)
    # Act
    quote = service.approve("DQ-1", "U04")
    # Assert
    assert quote.approver_decision == "approved"
    assert quote.approver_decided_by == "U04"


def test_non_routed_manager_cannot_approve(service, store):
    # Arrange: U01 (West manager) is not the routed approver for this quote.
    _seed(store)
    # Act / Assert
    with pytest.raises(NotAuthorized):
        service.approve("DQ-1", "U01")


def test_specialist_only_quote_fully_approved_after_specialist_decision_alone(
    service, store
):
    # Arrange: a specialist_only quote has approver_decision pre-set to
    # "not_required" by the pipeline (no manager/VP step needed).
    _seed(store, status="specialist_only", approver_id=None, approver_decision="not_required")
    # Act
    quote = service.approve("DQ-1", "S02")
    # Assert
    assert service.is_fully_approved(quote) is True


def test_approver_required_quote_needs_both_specialist_and_manager_approval(
    service, store
):
    # Arrange
    _seed(store)
    # Act: only the specialist has approved so far.
    quote = service.approve("DQ-1", "S02")
    # Assert: not fully approved until the manager/backup also approves.
    assert service.is_fully_approved(quote) is False
    quote = service.approve("DQ-1", "U04")
    assert service.is_fully_approved(quote) is True


def test_reject_by_authorized_actor_sets_final_rejected_state(service, store):
    # Arrange
    _seed(store)
    # Act
    service.reject("DQ-1", "U04")
    # Assert: further decisions on this quote are blocked.
    with pytest.raises(InvalidTransition):
        service.approve("DQ-1", "S02")


def test_unknown_user_id_is_denied(service, store):
    # Arrange
    _seed(store)
    # Act / Assert
    with pytest.raises(NotAuthorized):
        service.approve("DQ-1", "not-a-real-user")


def test_duplicate_quote_cannot_be_approved_or_rejected(service, store):
    # Arrange
    _seed(store, status="duplicate", approver_id=None, duplicate_of="DQ-0")
    # Act / Assert
    with pytest.raises(InvalidTransition):
        service.approve("DQ-1", "S02")


def test_list_pending_filters_by_role(service, store):
    # Arrange: one specialist_only quote pending specialist review, one
    # approver_required quote routed to U04, one duplicate (must be hidden).
    _seed(store, draft_id="DQ-S", prepared_by="S01", status="specialist_only",
          approver_id=None, approver_decision="not_required")
    _seed(store, draft_id="DQ-M", prepared_by="S01", status="approver_required",
          approver_id="U04")
    _seed(store, draft_id="DQ-D", prepared_by="S03", status="duplicate",
          approver_id=None, duplicate_of="DQ-S")

    # Act
    specialist_queue = service.list_pending_for("S02")
    manager_queue = service.list_pending_for("U04")

    # Assert
    assert {q.draft_id for q in specialist_queue} == {"DQ-S", "DQ-M"}
    assert {q.draft_id for q in manager_queue} == {"DQ-M"}
