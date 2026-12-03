# 01 — Rename `src/` to `ml/` and enforce the boundary

Status: ready
Blocked by: —

## What

Rename the package and rewrite `from src.` to `from ml.` everywhere (code, tests, README, setup scripts). Do **not** move `ml/cart/` + `ml/pricing/` here: eight import sites and two test files depend on them, and they have no destination until `backend/carts/` exists. The move belongs to ticket 05.

## Done when

- `ml/` contains detection, tracking, barcode, identification, events, input, evaluation, `common.py`, `pipeline.py`, `live_ui.py`.
- No file imports `src`.
- `app.py` and `cli.py` still run from the repo root against `ml/`.
- A pytest test greps `ml/` for Django imports and fails if any appear.
- `python -m pytest -q` passes for the perception tests.

## Notes

Land this as its own commit, before anyone else touches `src/`. The rename breaks every import at once.
