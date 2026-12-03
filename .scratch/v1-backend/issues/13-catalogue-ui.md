# 13 — Catalogue UI on the store profile

Status: done
Blocked by: 03, 10

## What

Dashboard catalogue management: list and search products, add a product (SKU, name, barcode, price, tax, detector classes), edit, deactivate, view price history, and CSV import.

## Done when

- A store manager can add a SKU and it becomes identifiable in the next session with no restart.
- A barcode collision inside the store shows a clear field error.
- Price edits append to history and show the previous value.
- CSV import reports which rows failed and why.
- Deactivating a product removes it from identification without deleting history.

## Notes

"A store profile can add different SKUs" is this ticket. It must not require a code change or a deploy.

