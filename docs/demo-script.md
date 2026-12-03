# CartSense demo script

Two windows on one laptop: the shopper at `/` and the dashboard at `/admin`.
The camera is a webcam aimed into a box or cart. The right half of the frame is
the cart zone (`config/config.yaml`), so moving an object into that half is the
“add” gesture and moving it out is the “remove” gesture.

## Pre-flight

```powershell
.\.venv\Scripts\python.exe backend\manage.py seed_demo
cd frontend; npm run build; cd ..
.\.venv\Scripts\python.exe backend\manage.py runserver
```

- Print `outputs/demo_barcodes.html` at 100% scale. Every symbol is a valid
  EAN-13 with quiet zones. Cut out the 13 labels and attach them to the demo
  objects, or hold the printed label in front of the camera.
- Sign in to the dashboard as `manager-a` / `cartsense`.
- The platform admin is `admin` / `cartsense`; `staff-a` has the plain staff
  role; `manager-b` owns the second store.

## Script

| # | Operator does | Audience should see | Criterion |
| --- | --- | --- | --- |
| 1 | Opens `/`. Picks “Demo Store — MG Road”. | A session starts, the camera preview is live, the cart is empty, and the bill is a zero total. | 1 Session initialisation |
| 2 | Holds the Mineral Water barcode toward the camera, then moves the bottle into the right half of the frame. | Within about a second a `bottle` track becomes `SKU-1001`; the cart gains 1 × Mineral Water; the total includes 5% tax. | 2 Product addition, 5 Pricing |
| 3 | Does the same gesture with the second bottle and keeps both in the zone. | The line quantity becomes 2, not two separate lines and not a duplicate charge. | 4 Repeated observations |
| 4 | Moves one bottle out of the right half and holds it out for three frames. | Quantity falls to 1; the line disappears when the last one leaves. | 3 Product removal |
| 5 | Shows a plain mug with its barcode turned away, moves it in. | An “item needs a person to check” banner appears and the total does **not** move. The dashboard’s Exceptions tab shows the crop, label and detector score. | 6 Uncertain recognition |
| 6 | In the dashboard, types a reason, chooses the mug, presses **Correct**. | The shopper’s cart and total update within a few seconds, camera still running. | 6 Uncertain recognition |
| 7 | With another mug unresolved, presses **Checkout**. | Checkout is refused and names the open exception; nothing closes and no transaction is written. | 8 Closure blocks unresolved |
| 8 | Resolves the exception, presses **Checkout** again. | The session closes with a transaction whose total equals the last bill. The camera stops. | 8 Closure blocks unresolved |
| 9 | Presses **Pay with placeholder gateway**. | A fake provider reference and “no real money moved” appear. The transaction total does not change. | out of scope, labelled |
| 10 | Stops the Django server for five seconds (or unplugs the camera), then restarts it. | The shopper reports the connection loss and keeps the last cart; when frames resume, the same event is not applied twice. | 7 Network interruption (live) |
| 11 | Opens the dashboard Overview and Sessions tabs. | Counts match the session just finished; the failure panel groups unresolved labels; the session detail shows events, the camera’s original claim, the staff answer and the audit trail; **Download CSV** gives one row per session. | 9 Retailer monitoring (live) |
| 12 | Signs in as `manager-a`, requests the other store’s session id directly. | `404`. The sessions, exceptions, products and CSV views contain only store A. | 10 Cross-store access denied |

Criteria 1–6, 8 and 10 also have automated tests (`pytest -q`). Criteria 7 and 9
are the scripted live steps above; they are not claimed as automated.

## Honest limits to say out loud

- The detector is generic COCO-80. It sees “bottle”, not “Mineral Water 500ml”.
  The barcode is the only SKU-level evidence, and the UI never claims accuracy.
- One process, one worker: two concurrent live sessions share the process but
  not tracker state.
- Payment is a fake adapter. No money moves.
- Analytics, offline retry, OCR, a grocery SKU model and fleet management are
  out of scope and labelled in the app.
