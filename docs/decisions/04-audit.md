# Phase 4 Decisions — Audit

1. **Audit granularity (decided under time pressure):** one row per action,
   storing a before/after of only the decision fields that changed, not a
   full quote snapshot. The full state is always reconstructable by joining
   `quotes` to `audit_log` on `draft_id`. Logged as a resolved open question
   in `docs/requirements/TODO.md`.
2. **Every action is attributed to an actor:** `system:pipeline` for
   automated processing (pricing/stock/routing/duplicate-detection), or the
   `X-User-Id` header value for a human decision. No action is ever
   anonymous.
3. **Append-only by construction, not by permission:** `store.py` never
   issues an `UPDATE`/`DELETE` against `audit_log`, only `INSERT`. In this
   exercise that's a code-level guarantee; production would also need a
   platform-level one (see `docs/decisions/05-production.md`).
4. **Stubbed:** nothing — all 6 Phase 4 requirements are implemented and
   tested against a real (temp-file) SQLite database, including a
   reconnect test proving durability across a process restart.
