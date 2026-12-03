# 16 — Seed data and the demo script

Status: ready
Blocked by: 03, 13

## What

A repeatable seed command: two stores, staff users for each role, and roughly a dozen products with real scannable barcodes and detector classes that the COCO model can actually see. Plus a written demo script mapping each step to a PRD acceptance criterion.

## Done when

- `manage.py seed_demo` from an empty database gives a working two-store demo.
- Printed barcodes for the demo products exist and decode from the webcam.
- The demo script lists, in order, what the operator does and what the audience should see.
- Seeding twice does not duplicate rows.
- Store B's catalogue deliberately differs from store A's.

## Notes

Pick demo products whose packaging the current model detects at all, and whose barcode is legible at 640×480. This is the difference between a demo and an apology.
