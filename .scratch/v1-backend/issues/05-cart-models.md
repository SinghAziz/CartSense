# 05 — Cart models and the apply service

Status: ready
Blocked by: 01, 03

## What

Port `ml/cart/session.py` onto `CartEvent`, `CartLine`, `Exception`, `AuditLog`. `CartEvent` is append-only. The apply service handles accepted ADD/REMOVE, duplicate suppression by `event_id` and `dedupe_key`, removal-exceeding-cart refusal, and audit writes. Move `ml/cart/` and `ml/pricing/` into `backend/carts/` as part of this ticket, so cart application and billing exist in exactly one place.

## Done when

- Replaying the same event twice changes the cart once.
- A REMOVE with no matching quantity does not change the cart and opens an Exception.
- Every state transition writes an audit row.
- `original_sku` and `original_event_type` survive confirmation unchanged.
- Tests ported from `tests/test_cart_billing.py` pass against the ORM.
