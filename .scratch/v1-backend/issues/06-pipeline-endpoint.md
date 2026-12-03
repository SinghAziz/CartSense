# 06 — Serve the pipeline: per-session runner and frame endpoint

Status: ready
Blocked by: 05

## What

A per-session pipeline runner that keeps tracker, event engine and inventory in process (ADR-0005), fed by `POST /api/sessions/{id}/frames` with a JPEG body, returning cart, bill, new events and open exceptions. Build the identifier and event engine from the store's catalogue.

## Done when

- One session's frames produce tracks, events and cart changes end to end from a browser.
- Two concurrent sessions do not share tracker state.
- A malformed or oversized frame returns 400, not a 500.
- First frame creates the runner lazily; closing the session evicts it.
- `shortcut:` comment on the single-worker assumption, pointing at ADR-0005.

## Notes

Clone the configured `ml` pipeline object per session; do not reuse one detector instance across sessions for cart state.
