# Demo rehearsal log

Two full scripted rehearsals on the development machine, against a running
Django server with `seed_demo` data.

- Date: 2026-12-03
- Host: Windows, CPU ONNX Runtime, SQLite, `runserver` with one worker
- Command: `python scripts/rehearse.py --base http://127.0.0.1:8000 --store demo-store`
- The script exercises the same endpoints the browser does: register, start
  session, one real JPEG through the model, catalogue read, manual add, manual
  remove, add again, close, fake payment.

## Results

| Step | Run 1 | Run 2 |
| --- | ---: | ---: |
| health | 0.01s | 0.01s |
| register device | 0.02s | 0.01s |
| start session | 0.03s | 0.02s |
| one real frame (warm model) | 0.18s | 0.19s |
| read catalogue | 0.02s | 0.02s |
| manual add | 0.06s | 0.11s |
| manual remove | 0.08s | 0.09s |
| manual add (again) | 0.07s | 0.07s |
| close | 0.03s | 0.04s |
| fake payment | 0.02s | 0.02s |
| **scripted total** | **0.53s** | **0.57s** |

Both runs closed with 1 item, a 2100 paise bill (2000 + 5% tax) and
`CONFIRMED_UNPAID`, then a `fake/SUCCEEDED` payment. A cold first frame that
loads the ONNX session measured about 0.7s in an earlier attempt.

The live camera half is human-paced: three confirming frames at 2.5 fps plus
inference is roughly 1–1.5s per event, and the whole add → review → checkout
script is well under the two-minute target for the checkout half.

## What the rehearsals found

- One real frame decodes, runs detection, tracking and identification, and
  returns the cart shape. No event fires from a single frame, which is correct:
  the event engine needs a confirmed zone transition.
- The first rehearsal script passed a `(status, body)` tuple where it expected
  the body; fixed in `scripts/rehearse.py` before the recorded runs.
- `seed_demo` is idempotent and the rehearsal can be run repeatedly without
  duplicating products or staff roles.
- In the browser pass, signing into the dashboard in the second window made the
  shopper's next `POST /api/sessions` return 403: the shared browser profile sent
  the staff session cookie, so Django authenticated the request as a staff user
  and `IsDevice` refused it. Device calls now use `credentials: "omit"`, so the
  phone surface sends only its token even while a staff session is open in the
  same browser. This is the two-window demo rig, so it had to work.

## Network-off pass

Not automated. For the live demo, stop the Django server for five seconds while
the shopper is running: the panel reports the lost connection and keeps the last
cart. Restart the server; the loop reconnects. Replaying the same frame does not
double-count because `event_id` and `dedupe_key` are suppressed.

## Limits

- The scripted half does not drive a physical camera. The camera gesture and the
  barcode print-out are rehearsed manually with the printed sheet from
  `outputs/demo_barcodes.html`.
- Timings are from this machine; a slower laptop will add model latency, not
  change the order of steps.
