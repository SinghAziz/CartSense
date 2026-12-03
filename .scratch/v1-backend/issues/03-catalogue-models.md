# 03 — Catalogue models, admin, CSV import

Status: ready
Blocked by: 02

## What

`Store`, `Product` (store-owned), `ProductBarcode`, `ProductDetectorClass`, `PriceRecord`. Unique constraint on `(store, sku_code)` and `(store, barcode)`. Price change appends a `PriceRecord` and updates `Product.price_paise`. CSV import endpoint for a store profile. Django admin registered as the stopgap UI.

## Done when

- Adding a product in one store is invisible to another store.
- The same barcode can exist in two stores but not twice in one.
- Changing a price appends a `PriceRecord` and does not touch any existing cart line.
- A CSV of SKU, name, barcode, price, category imports and reports row-level errors.
- Seeded catalogue of the existing `data/catalog.json` products with INR prices.

## Notes

Catalogue edits are additive at the data layer — no code or model change to add a SKU. That is the modularity requirement.
