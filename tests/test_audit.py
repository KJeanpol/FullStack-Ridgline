import pytest

from app import audit
from app.review_service import ReviewService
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
        draft_id="DQ-1", rfq_id="RFQ-1", customer_id="C1001", prepared_by="S01",
        status="approver_required", net_total="30000.00", effective_discount_pct="20.00",
        approver_id="U04", duplicate_of=None, specialist_review_flags=[],
        specialist_decision=None, specialist_decided_by=None,
        approver_decision=None, approver_decided_by=None,
        created_at="2026-10-12T08:00:00-05:00",
    )
    defaults.update(overrides)
    store.upsert_quote(QuoteRecord(**defaults))


def test_audit_entry_created_on_pipeline_processing(store, processing_clock):
    # Arrange/Act: the pipeline records an entry when it first creates a quote.
    audit.record_action(
        store, processing_clock, "DQ-1", "system:pipeline", "quote_processed",
        before=None, after={"status": "approver_required"},
    )
    # Assert
    trail = audit.get_trail(store, "DQ-1")
    assert len(trail) == 1
    assert trail[0]["actor_id"] == "system:pipeline"
    assert trail[0]["action"] == "quote_processed"
    assert trail[0]["before"] is None
    assert trail[0]["after"] == {"status": "approver_required"}


def test_audit_entry_created_on_approve(service, store):
    # Arrange
    _seed(store)
    # Act
    service.approve("DQ-1", "S02")
    # Assert
    trail = audit.get_trail(store, "DQ-1")
    assert any(e["action"] == "specialist_approved" for e in trail)
    entry = next(e for e in trail if e["action"] == "specialist_approved")
    assert entry["actor_id"] == "S02"
    assert entry["before"]["specialist_decision"] is None
    assert entry["after"]["specialist_decision"] == "approved"


def test_audit_entry_created_on_reject(service, store):
    # Arrange
    _seed(store)
    # Act
    service.reject("DQ-1", "U04")
    # Assert
    trail = audit.get_trail(store, "DQ-1")
    entry = next(e for e in trail if e["action"] == "approver_rejected")
    assert entry["before"]["approver_decision"] is None
    assert entry["after"]["approver_decision"] == "rejected"


def test_audit_entries_ordered_chronologically_and_never_deleted(service, store):
    # Arrange
    _seed(store)
    # Act: two actions on the same quote.
    service.approve("DQ-1", "S02")
    service.approve("DQ-1", "U04")
    # Assert: both entries present, in the order they happened, nothing lost.
    trail = audit.get_trail(store, "DQ-1")
    assert [e["action"] for e in trail] == ["specialist_approved", "approver_approved"]


def test_audit_trail_queryable_by_draft_id(service, store):
    # Arrange: actions on two different quotes.
    _seed(store, draft_id="DQ-1", prepared_by="S01")
    _seed(store, draft_id="DQ-2", prepared_by="S01")
    # Act
    service.approve("DQ-1", "S02")
    service.approve("DQ-2", "S03")
    # Assert: each draft's trail only contains its own entries.
    trail_1 = audit.get_trail(store, "DQ-1")
    trail_2 = audit.get_trail(store, "DQ-2")
    assert {e["draft_id"] for e in trail_1} == {"DQ-1"}
    assert {e["draft_id"] for e in trail_2} == {"DQ-2"}


def test_duplicate_detection_is_audited(store, processing_clock):
    # Arrange/Act: the pipeline records why a draft was marked duplicate.
    audit.record_action(
        store, processing_clock, "DQ-24110", "system:pipeline", "duplicate_detected",
        before={"status": None}, after={"status": "duplicate", "duplicate_of": "DQ-24102"},
    )
    # Assert
    trail = audit.get_trail(store, "DQ-24110")
    assert trail[0]["after"]["duplicate_of"] == "DQ-24102"


def test_sqlite_store_persists_across_reconnect(tmp_path, processing_clock):
    # Arrange
    db_path = tmp_path / "persist.db"
    store1 = Store(db_path)
    _seed(store1)
    audit.record_action(
        store1, processing_clock, "DQ-1", "system:pipeline", "quote_processed",
        before=None, after={"status": "approver_required"},
    )
    store1.close()

    # Act: reopen the same file as a fresh Store instance.
    store2 = Store(db_path)

    # Assert: the quote and its audit trail are both still there.
    assert store2.get_quote("DQ-1") is not None
    assert len(audit.get_trail(store2, "DQ-1")) == 1
    store2.close()
