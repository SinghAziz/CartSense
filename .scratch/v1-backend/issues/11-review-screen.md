# 11 — Exception review screen

Status: ready
Blocked by: 08, 10

## What

Dashboard queue of open exceptions: crop thumbnail, event type, detector score, evidence, timestamp, current guess. Actions: confirm, correct to another SKU, reject — each with a required reason.

## Done when

- The queue filters by store and by open/resolved.
- Correcting sets the SKU and immediately changes the shopper cart and bill.
- Reject removes it from the queue and leaves the cart alone.
- A reason is mandatory; blank is rejected server-side too.
- Resolved items leave an audit trail visible in the session detail.

## Notes

FR-07 and UAT 6 live here. Staff corrections are the product's honesty mechanism, not an edge case.
