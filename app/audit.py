"""Single job: audit recording and retrieval policy (rule 12).

Every action is recorded: who (actor_id), what (action), when (clock,
injected - never datetime.now() here), and the before/after of whichever
decision fields changed. Persistence itself lives in store.py; this module
owns the *shape* of an audit entry.
"""
from __future__ import annotations

from typing import Optional

from app.clock import Clock
from app.store import Store


def record_action(
    store: Store,
    clock: Clock,
    draft_id: str,
    actor_id: str,
    action: str,
    before: Optional[dict],
    after: Optional[dict],
) -> None:
    store.append_audit(
        draft_id=draft_id,
        actor_id=actor_id,
        action=action,
        before=before,
        after=after,
        at=clock.now().isoformat(),
    )


def get_trail(store: Store, draft_id: str) -> list[dict]:
    return store.audit_trail_for(draft_id)
