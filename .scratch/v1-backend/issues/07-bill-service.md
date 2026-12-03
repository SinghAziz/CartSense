# 07 — Bill service

Status: ready
Blocked by: 03, 05

## What

Port `compute_bill` to the ORM: read `CartLine` snapshots, apply the product's tax rate, and return lines, subtotal, tax, total in paise, currency, status and warnings. Status is `PROVISIONAL` when any exception is open or a line is unpriced, otherwise `CONFIRMED_UNPAID`.

## Done when

- The bill never reads a current catalogue price — only the line snapshot.
- Changing a product price after a line exists leaves that bill unchanged.
- Open exceptions force `PROVISIONAL`.
- Arithmetic is integer paise; totals match a hand-computed fixture.
- `unit_price_paise` and `tax_paise` are on each line.

## Notes

Tax is one flat rate per product, default 0. Discounts and coupons are out of scope.
