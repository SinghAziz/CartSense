# 05 — Cart models and the apply service

Status: done
Blocked by: 01, 03

## What

Port `ml/cart/session.py` onto `CartEvent`, `CartLine`, `Exception`, `AuditLog`. `CartEvent` is append-only. The apply service handles accepted ADD/REMOVE, duplicate suppression by `event_id` and `dedupe_key`, removal-exceeding-cart refusal, and audit writes.

Do **not** move `ml/cart/` and `ml/pricing/` wholesale: `ml/identification/identifier.py` imports `ml.pricing.catalog.norm_barcode` and `ml/pipeline.py` imports `ml.cart.inventory`, so moving them is an import cycle, not a cleanup. The authoritative cart lives in `backend/carts/services.py`; the in-memory class is the ML console's scratch cart and says so in its docstring.

## Done when

- Replaying the same event twice changes the cart once.
- A REMOVE with no matching quantity does not change the cart and opens an Exception.
- Every state transition writes an audit row.
- `original_sku` and `original_event_type` survive confirmation unchanged.
- Tests ported from `tests/test_cart_billing.py` pass against the ORM.
