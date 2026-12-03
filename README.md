# CartSense

CartSense turns a camera into a shopping cart. Frames come from the browser, the
perception pipeline runs on the server, Django owns the cart and the verified
bill, and React renders both the shopper and the retailer dashboard.

`frame → YOLOX ONNX detection → ByteTrack → barcode association → identification → Cart Event → cart → bill`

The detector is a generic COCO-80 model. It recognises classes such as `bottle`,
`banana` and `cup`, **not** grocery SKUs. A barcode is the only SKU-level
evidence; anything unresolved goes to a person instead of the bill.

This repository also still contains the local ML inspection console from the
original prototype. It is a developer tool, not the product; see
[ML console](#ml-console).

## What runs where

```
frontend/   Vite + React: shopper at /, dashboard at /admin
backend/    Django + DRF: data, cart state, API, auth, staff roles
ml/         Perception library; imports no Django (enforced by a test)
docs/       PRD, ADRs, demo script
.scratch/   Spec and delivery tickets
```

Transport is request/response only. There are no WebSockets, no Redis and no
Celery: one worker holds the live pipeline state (ADR-0005), and the dashboard
polls every 3 seconds.

## Requirements

- Python 3.10–3.12, 64-bit
- Node.js 20 or newer (the frontend is Vite 6 / React 19)
- A webcam for the live demo
- Internet access for the first install

## First-time setup

### Windows

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\setup-windows.ps1
.\frontend\npm.cmd install   # or: cd frontend; npm install
```

### macOS

```bash
chmod +x setup-macos.sh
./setup-macos.sh
cd frontend && npm install && cd ..
```

The setup script creates `.venv` and installs the Python dependencies; the
backend needs the ML runtime, so `requirements-backend.txt` includes
`requirements.txt`.

## Bring up the demo

```powershell
.\scripts\demo.ps1
```

That one command migrates the database, seeds two stores and four accounts,
builds the frontend, prints the barcode sheet path, and starts Django on
<http://127.0.0.1:8000>. Open `/` in one window and `/admin` in another.

Manual equivalent:

```powershell
.\.venv\Scripts\python.exe backend\manage.py migrate
.\.venv\Scripts\python.exe backend\manage.py seed_demo
cd frontend; npm run build; cd ..
.\.venv\Scripts\python.exe backend\manage.py runserver
```

For frontend work, `npm run dev` serves Vite on <http://localhost:5173> and
proxies `/api`, `/admin` and `/auth` to Django. The Django process must be
running too.

### Demo accounts

| User | Role | Store |
| --- | --- | --- |
| `admin` | platform admin (no store, can switch) | all |
| `manager-a` | store manager | `demo-store` |
| `manager-b` | store manager | `demo-store-north` |
| `staff-a` | staff | `demo-store` |

Password for all seeded accounts: `cartsense`. Pass `--password` to
`seed_demo` to change it.

### Printable barcodes

`seed_demo` writes `outputs/demo_barcodes.html`. Print it at 100% scale; each
symbol is a checksum-valid EAN-13 with quiet zones, so the webcam decoder can
read it. Attach the labels to the objects you will show the camera.

The step-by-step script, including the two live-only criteria, is
[docs/demo-script.md](docs/demo-script.md).

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

This runs the ML unit tests and the Django tests against a throwaway database.
It includes the eight automated PRD §12 criteria in
`backend/carts/test_uat.py`: initialisation, addition, removal, duplicate
suppression, snapshot pricing, uncertain recognition, blocked closure and
cross-store denial. Network interruption (7) and retailer monitoring (9) are
scripted live steps, not automated claims.

Useful single commands:

```powershell
.\.venv\Scripts\python.exe -m pytest backend/carts/test_uat.py -q
.\.venv\Scripts\python.exe backend\manage.py check
```

## What is and is not in this phase

Implemented: store-scoped catalogue with CSV import and price history, device
tokens, sessions, live frames through the real model, cart events and lines,
snapshot bills, exceptions with one retained crop and an audit trail, staff
roles and store scoping, session review, CSV export, checkout with a frozen
transaction, and a payment seam with a fake provider.

Visible placeholders, labelled “Not in this phase” on both screens: demand and
inventory analytics, offline event replay, OCR, a grocery SKU model, multi-store
fleet management, real payments/POS, and discounts or coupons.

## How the pieces fit

- **A Cart Event is a claim.** The camera’s original SKU and event type are kept
  even when a person corrects the event.
- **The cart is authoritative on the server** (`backend/carts/services.py`). Raw
  detections never change it, duplicates are suppressed by event id and dedupe
  key, and a removal never goes negative.
- **The bill reads snapshots** (`backend/carts/billing.py`): unit price, tax rate
  and name are copied onto the cart line when it is created, so a later price
  edit cannot rewrite a bill (ADR-0004).
- **One worker, in-process runners** (`backend/carts/perception.py`): the
  detector is stateless and shared; tracker, inventory and event engine are per
  session and evicted on close (ADR-0005).
- **Payment is downstream** (ADR-0003): a closed transaction has at most one
  payment, and no bill or transaction total reads payment state.

### API surface

Device (`X-Device-Token`): `POST /api/devices/register`, `GET /api/stores`,
`POST /api/sessions`, `GET /api/sessions/{id}`, `POST /api/sessions/{id}/frames`,
`POST /api/sessions/{id}/manual-events`, `POST /api/sessions/{id}/close`,
`GET /api/sessions/{id}/events`, `POST /api/sessions/{id}/payment`.

Staff (Django session cookie, CSRF on writes): `POST /api/auth/login`,
`POST /api/auth/logout`, `GET /api/auth/session`, `GET /api/staff/overview`,
`GET/POST /api/staff/products`, `PATCH /api/staff/products/{id}`,
`GET /api/staff/products/{id}/prices`, `POST /api/staff/products/import`,
`GET /api/staff/exceptions`, `GET /api/staff/exceptions/{id}/crop.jpg`,
`POST /api/staff/exceptions/{id}/resolve`, `GET /api/staff/sessions`,
`GET /api/staff/sessions/{id}`, `GET /api/staff/reports/sessions.csv`,
`GET /api/staff/stores`.

## Operations and honest limits

- Exception crops are the one exception to “frames die in RAM”. They are
  200×200 JPEGs, kept only while a question may need answering, and deleted 24
  hours after resolution. Run `manage.py daily_check` from the scheduler; it
  wraps `prune_crops`.
- Data lives in SQLite (`backend/db.sqlite3`). That fits one demo worker, not a
  fleet. `select_for_update` is a no-op there, which the single-worker
  assumption covers.
- Device tokens are stored as SHA-256 hashes; frames are not persisted.
- Django serves the built `frontend/dist` bundle directly. Put a real web server
  in front of `/assets/` before deploying; this is marked as a shortcut in
  `backend/cartsense/urls.py`.
- Set `CARTSENSE_SECRET_KEY`, `CARTSENSE_DEBUG=0` and `CARTSENSE_ALLOWED_HOSTS`
  outside local development. `CARTSENSE_CSRF_ORIGINS` exists for the Vite dev
  proxy.
- `/api/devices/register` has no rate limit. Add one before exposing it.
- The generic COCO detector will miss packaging it has no class for. The demo
  products are chosen so `bottle`, `banana`, `apple`, `orange`, `cup` and `book`
  are present, and the UI says the detector score is raw, not an accuracy rate.

## ML console

These still work from the repository root and are documented here only so the
layout is clear:

```bash
python cli.py image data/samples/bus.jpg   # annotate one image
python cli.py video clip.mp4 --out outputs/out.mp4
python cli.py live 0                       # local OpenCV window
python -m streamlit run app.py             # original browser inspector
```

`app.py` and `cli.py` are the internal inspection console. They are not the
product, they do not own the authoritative cart, and the dashboard is not built
from them. The old standalone `index.html` prototype and its evaluation report
were removed.

## Troubleshooting

- **No camera:** the shopper says the camera is off or unavailable and keeps the
  cart it has. Check the browser’s camera permission for `127.0.0.1`.
- **Camera unavailable / model load error:** the first frame loads the ONNX
  model; the server log names the failure. Confirm `models/yolox_tiny.onnx`
  exists.
- **Barcode does not decode:** print the sheet at 100% scale, keep the quiet
  zones, and hold the label still for two or three frames at 640×480.
- **Dashboard says 403:** log in again; staff endpoints require a role, and a
  device token cannot be used as a staff session.
