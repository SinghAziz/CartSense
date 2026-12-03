# Spec — serve the trained model through a backend to a front end

**Status:** approved for build
**Source of truth:** `docs/PRD CartSense.md`, `docs/CartSense Patent.md`, `GLOSSARY.md`
**Branch:** `daanveer/v1`

## Goal

Turn the local Python prototype into a servable system: a browser captures frames from a camera, Django runs the existing perception pipeline and owns cart state, and React renders the shopper cart and the retailer dashboard. The PRD's MVP is the scope; the model itself is not retrained in this phase.

## In scope

| Area | Delivered |
| --- | --- |
| Session lifecycle | Device registration, session start against a store, session closure (FR-01, FR-08) |
| Perception | Existing YOLOX → ByteTrack → barcode → identification → event engine, served over HTTP |
| Cart state | Cart Events, Cart Lines, duplicate suppression, cart-state reconciliation (FR-02, FR-03) |
| Billing | Deterministic paise bill with provisional/confirmed status and price snapshots (FR-04) |
| Shopper UI | Camera capture, live cart, running total, unresolved-item banner, checkout (FR-05) |
| Catalogue | Per-store products, barcodes, detector classes, price history, CSV import, store profile UI (FR-06) |
| Exceptions | Exception queue with one retained crop, confirm/correct/reject, audit trail (FR-07) |
| Dashboard | Sessions, exceptions, failure hotspots, CSV export, store scoping (FR-09) |
| Payment | `PaymentProvider` seam with a fake provider and visible placeholder labelling (FR-08) |
| Multi-store | Store-scoped catalogues, roles, query isolation |

## Out of scope — placeholders, labelled in-app

Payments (fake provider), demand/inventory analytics (FR-10), offline event queue (FR-11 retry), OCR, a dedicated grocery SKU model, multi-store fleet management, POS integration, discounts and coupons, payment-linked shopper identity. Each gets a visible "not in this phase" notice so a reviewer never mistakes a stub for a bug.

## Architecture

```
backend/   Django: data, cart state, API, auth
frontend/  Vite + React: shopper UI and dashboard
ml/        Perception library; imports no Django
```

`ml/` owns detection, tracking, barcode, identification and event construction; its output is a **Cart Event**. `backend/carts/` decides what a **Cart Event** does to a **Digital Cart** and computes the **Verified Bill**. A pytest test fails if anything under `ml/` imports Django.

The existing `src/` becomes `ml/`. `ml/pricing/catalog.py` and `ml/cart/inventory.py` stay: identification needs the catalogue to resolve barcodes, and the track lifecycle is perception, not cart state. The authoritative cart is `backend/carts/services.py`; `ml/cart/session.py` remains only as the local ML console's scratch cart and must not grow new rules.

## Data model

| Table | Fields |
| --- | --- |
| `Store` | name, slug, location, currency (`INR`) |
| `Product` | store FK, sku_code, name, category, price_paise, tax_rate, active · unique(store, sku_code) |
| `ProductBarcode` | product FK, barcode · unique(store, barcode) |
| `ProductDetectorClass` | product FK, label |
| `PriceRecord` | product FK, price_paise, valid_from |
| `Device` | device_id, token hash, app_version, created_at (no store) |
| `ShoppingSession` | store FK, device FK, status, started_at, closed_at, last_frame_at |
| `CartLine` | session FK, product FK, qty, unit_price_paise, name_snapshot |
| `CartEvent` | session FK, event_id, event_type, state, original_sku, original_event_type, detector_score, evidence, dedupe_key, frame_idx, timestamp, processing_status |
| `Exception` | event FK one-to-one, reason, status, resolution, resolved_sku, resolved_event_type, resolved_by, resolved_at, crop (deleted 24 h after resolution) |
| `Transaction` | session FK, subtotal_paise, verification_status, created_at |
| `Payment` | transaction FK, provider, amount_paise, status, provider_ref, created_at |
| `AuditLog` | session FK, action, event FK nullable, detail JSON, created_at |

`CartEvent` is append-only: resolution never rewrites its original fields (see round-two decision). No `DeviceHealthLog` table — session heartbeat covers FR-09 in this phase.

## API

Device (token auth):

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/devices/register` | Issue device id + token |
| POST | `/api/sessions` | Start a session for a store |
| GET | `/api/sessions/{id}` | Cart, bill, open exceptions, status |
| POST | `/api/sessions/{id}/frames` | JPEG body → cart, bill, new events |
| POST | `/api/sessions/{id}/manual-events` | Operator-created ADD/REMOVE |
| POST | `/api/sessions/{id}/close` | Verify and close; 409 if unresolved |
| GET | `/api/sessions/{id}/events` | Event ledger |

Staff (session cookie):

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/auth/login`, `/auth/logout` | Staff session |
| GET | `/api/staff/overview` | Counts, recent failures |
| GET/POST/PATCH | `/api/staff/products` | Catalogue CRUD (store manager) |
| POST | `/api/staff/products/import` | CSV import |
| GET | `/api/staff/products/{id}/prices` | Price timeline |
| GET | `/api/staff/exceptions`, `/.../crop.jpg` | Queue and crop |
| POST | `/api/staff/exceptions/{id}/resolve` | Confirm / correct / reject |
| GET | `/api/staff/sessions`, `/api/staff/sessions/{id}` | Session review |
| GET | `/api/staff/reports/sessions.csv` | Export |
| GET | `/api/staff/stores` | Platform admin only |

Transport is request/response only: no Channels, no Redis, no Celery. The dashboard polls every 3 s.

## Screens

**Shopper** (`/`): choose store → start session → camera preview with capture loop → cart lines with quantities and prices → running total with provisional/confirmed badge → unresolved banner → checkout and closure result → placeholder payment notice.

**Dashboard** (`/admin`): login → overview → catalogue (list, add, edit, CSV import, price history) → exceptions queue (crop, evidence, resolve) → sessions list and detail → CSV export → "not in this phase" panels for analytics, payments, fleet.

## Acceptance mapping

| PRD §12 criterion | How proven |
| --- | --- |
| 1 Session initialisation | Automated |
| 2 Product addition | Automated |
| 3 Product removal | Automated |
| 4 Repeated observations | Automated |
| 5 Pricing | Automated |
| 6 Uncertain recognition | Automated |
| 7 Network interruption | Live demo script |
| 8 Session closure blocks unresolved | Automated |
| 9 Retailer monitoring | Live demo script |
| 10 Cross-store access denied | Automated |

**Demo rig:** laptop, external webcam aimed into a box or cart, shopper UI in one window, dashboard in a second. Store is chosen in the UI; a cart-mounted QR is the production path and is not built.

## Six-week plan

| Week | Theme | Tickets |
| --- | --- | --- |
| 1 | Foundations | 01–05 |
| 2 | Serve the model | 06–09 |
| 3 | Review and closure | 10–12 |
| 4 | Catalogue and dashboard | 13–15 |
| 5 | Proof and honesty | 16–17 |
| 6 | Demo | 18 plus buffer |

## Known limits

- Generic COCO detector: recognition is barcode-first; `auto_accept_requires_barcode` stays on, and the UI must never claim SKU-level accuracy.
- One worker (ADR-0005): concurrent live sessions in one process, not horizontally scaled.
- Scale images to 640×480 for upload and 416 for the detector; three confirming frames at 2–3 fps means roughly 1–1.5 s to an accepted event.
- The PRD's `Capstone CartSense Objective and Description.pdf` could not be read when this spec was written; if it adds graded requirements, this spec needs a revision.
