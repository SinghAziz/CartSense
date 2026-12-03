# 10 — Staff auth, roles, store scoping

Status: ready
Blocked by: 02, 04

## What

Django session login for staff, roles `platform_admin` / `store_manager` / `staff`, store membership, and a shared queryset filter so no endpoint can return another store's rows.

## Done when

- A store manager of store A gets 404 or empty results for store B's sessions, exceptions and products.
- `staff` can resolve exceptions but cannot edit the catalogue.
- `platform_admin` can see all stores and switch.
- Every staff endpoint is authenticated; unauthenticated calls get 403.
- One test asserts isolation for sessions, exceptions, products and export.

## Notes

UAT criterion 10. This is the one security boundary in the product — do it before the dashboard grows.
