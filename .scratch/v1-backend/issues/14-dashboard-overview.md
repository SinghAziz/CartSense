# 14 — Dashboard overview, sessions, failures, export

Status: ready
Blocked by: 05, 10, 12

## What

Overview counts (open sessions, open exceptions, closed transactions, recent failures), session list and detail with the event ledger, a "frequent detection failures" panel grouped by detector label, and CSV export of sessions.

## Done when

- Overview numbers match the underlying rows.
- Session detail shows events, resolutions and audit entries in order.
- Failure panel groups unresolved identifications by label, so staff can see which products the camera struggles with.
- CSV export contains one row per session with store, total, status, exception count.
- Everything is store-scoped per ticket 10.

## Notes

FR-09. This is also the "don't overclaim" surface: show the generic-detector caveat here rather than burying it in a README.
