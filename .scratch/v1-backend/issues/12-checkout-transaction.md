# 12 — Checkout verification, transaction, closure

Status: done
Blocked by: 05, 07, 10

## What

`POST /api/sessions/{id}/close`: refuse while exceptions are open, otherwise write a `Transaction` with the verified total and verification status, freeze the cart, and mark the session closed. A closed session accepts no more events.

## Done when

- Closing with an open exception returns 409 and names the exceptions.
- A successful close writes a transaction whose total equals the bill at close time.
- Posting a frame to a closed session is rejected, not silently applied.
- A closed session's cart cannot change through any endpoint.
- UAT 8 has an automated test.

## Notes

No money moves here (ADR-0003). Verification status records how the bill was checked, not whether it was paid.

