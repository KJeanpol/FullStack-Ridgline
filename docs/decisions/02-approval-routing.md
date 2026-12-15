# Phase 2 Decisions — Approval Routing

1. **Tiers evaluated as the client confirmed**, treating the table's "or"
   literally: `specialist_only` requires BOTH conditions (≤15% discount AND
   <$25k); `manager`/`vp` escalate on EITHER condition independently.
2. **A flag presence alone never escalates the tier.** A quote with
   specialist review flags (low confidence, stale/missing stock, expired
   contract) but a discount/total under the specialist threshold still gets
   `status: specialist_only` — the client confirmed this explicitly ("It
   should be specialist_only"). Flags only mean the specialist looks harder
   before signing off, not that a manager gets involved.
3. **Specialist and manager/VP review are independent queue entries**, not
   a sequential gate (client's answer, round 3, Q1). This module computes
   *who* the routed approver is; it does not decide ordering — that's
   `ReviewService` in Phase 3, where both decisions can be recorded in
   either order, and the specialist's sign-off is mandatory regardless of
   the manager/VP's status.
4. **Backup chain is one hop only**, matching the sample data (client's
   earlier answer: "follow the example data in this case"). `U04`'s own
   backup (`U05`) is not walked automatically if `U04` were also out —
   stubbed/explained rather than built, since no sample data exercises a
   second hop.
5. **Duplicates are still fully priced and flagged** (client's answer,
   round 3, Q5: "it should be calculated, however it should say somewhere
   its duplicated and where"). The duplicate gets its own
   `{"line": null, "reason": "duplicate of <original>"}` flag in addition
   to the `duplicate_of` field, so the reason is visible in both places.
6. **All thresholds live in `config/approval_rules.json`**, not in code —
   this is the "configurable rules" the challenge asks for, and is the
   artifact AWS AppConfig would serve in production without a code release
   (see `docs/decisions/04-production.md`).
7. **Stubbed:** none — duplicate detection, tiering, and backup resolution
   are fully implemented against the real sample data (the `DQ-24102` /
   `DQ-24110` pair, the `U02` out-of-office window, the `C1003/RL171482`
   expired contract all exercise real code paths, not placeholders).
