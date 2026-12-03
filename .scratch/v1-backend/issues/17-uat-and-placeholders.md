# 17 — UAT automation and placeholder sweep

Status: done
Blocked by: 12, 14, 15

## What

Automate the eight testable PRD §12 criteria as Django tests, and sweep every screen for the out-of-scope list so each stub is labelled instead of pretending.

## Done when

- Automated tests cover: initialisation, addition, removal, duplicate suppression, pricing, uncertain recognition, closure with unresolved, cross-store denial.
- A single test command runs them all against a throwaway database.
- Analytics, fleet management, offline queue, OCR, SKU-model and real payment each show a visible "not in this phase" notice.
- No screen claims recognition accuracy, payment taken, or inventory truth.
- Network interruption (7) and retailer monitoring (9) have scripted live steps in the demo script instead.

## Notes

The honesty sweep is a deliverable, not polish. A reviewer who mistakes a stub for a bug is a failure of the UI.

