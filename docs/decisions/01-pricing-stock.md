# Phase 1 Decisions — Pricing and Stock

1. **Net total / effective discount formula (confirmed by client):**
   `net_total = Σ(resolved_unit_price × qty × (1 − proposed_discount_pct/100))`;
   `list_total = Σ(list_price × qty)` (always undiscounted);
   `effective_discount_pct = (1 − net_total/list_total) × 100`. This means
   contract pricing itself contributes to the effective discount, not just
   the proposed discount on top of it.
2. **Expired contract prices are never used for calculation, but are always
   recorded** (expired price + expiry date) on the line, per the client's
   instruction: "calculated and marked... so we have a record of it."
3. **Rounding happens once, at the edge.** All intermediate Decimal math
   (price × qty × discount, sums) stays full precision; `to_money()` /
   `to_percent()` (ROUND_HALF_UP, 2dp) are called only when producing
   `net_total` / `effective_discount_pct` for output. Per `product.md`
   steering, not a separate ask from the client.
4. **Insufficient stock is flagged, including the fully-depleted case**, per
   the client: "insufficient stock should be flagged, so we can be aware
   that we are running out of stock." Two distinct reasons are produced:
   "out of stock in all warehouses" (total = 0) vs. "insufficient stock"
   (total > 0 but < requested qty) — same mechanism, different wording,
   covered by one parametrized test.
5. **Stock API retries:** exponential backoff (`backoff_base * 2^attempt`),
   capped at `STOCK_API_MAX_RETRIES` (default 3), on both 503 responses and
   transport-level errors (timeouts, connection failures). Exhausted
   retries produce `StockResult(unavailable=True)`; the quote is flagged
   "stock unavailable after retries," never blocked and never guessed.
6. **Stubbed:** nothing in Phase 1 is a stub — pricing and stock-check logic
   is fully implemented against the real sample data and a real (mock)
   HTTP stock API.
7. **Open with the client (tracked in `docs/requirements/TODO.md`):**
   effective-discount/pricing is treated as a single point-in-time value;
   there's no modeling of multiple concurrent discount versions. Flagged as
   something to verify with Ridgeline before this goes further.
