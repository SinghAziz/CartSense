# 09 — Shopper UI

Status: ready
Blocked by: 06, 07, 08

## What

The FR-05 screen: store picker, start session, camera preview, capture loop at 2–3 fps posting JPEG frames, cart lines with quantity and price, running total with status badge, unresolved-items banner, manual event entry, checkout button, closure result.

## Done when

- A webcam session adds and removes items and the total moves with them.
- An unresolved item shows as a banner, not as a silent line in the total.
- The status badge distinguishes provisional from confirmed.
- Turning the camera off reports device/connection state instead of hanging.
- Checkout is blocked with a clear message while exceptions are open.
- The payment area is visibly labelled as a placeholder gateway.

## Notes

Browser-side capture only: `getUserMedia` → canvas → JPEG blob. No inference in the browser.
