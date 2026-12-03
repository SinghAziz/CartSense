# 08 — Exceptions and retained crops

Status: ready
Blocked by: 05, 06

## What

Every `NEEDS_REVIEW` event opens an `Exception` (reason, evidence, frame reference). Store one cropped JPEG per exception at 200×200, deleted 24 h after resolution. Resolution endpoint: confirm, correct to another SKU, or reject, with a required reason.

## Done when

- An unresolved identification produces exactly one open exception.
- The crop is isolated to the detected box, not the whole frame.
- A management command deletes resolved crops older than 24 h, and runs in the daily check.
- Resolution records `resolved_by`, `resolved_sku`, `resolved_event_type`, and appends an audit row.
- Rejecting leaves the cart unchanged; confirming applies the cart delta.
- Resolving an exception twice is a 409, not a double apply.

## Notes

The crop is a deliberate, bounded exception to "frames die in RAM" (patent F vs PRD §9). Say so in the module docstring.
