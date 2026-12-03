"""Rehearse the shopper flow against a running server and print step timings.

Usage (with `manage.py runserver` already running and seed_demo done):

    python scripts/rehearse.py --base http://127.0.0.1:8000 --store demo-store
"""

import argparse
import json
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def call(base, method, path, token=None, body=None, content_type=None):
    headers = {}
    if token:
        headers["X-Device-Token"] = token
    if body is not None and content_type:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(
        base + path, data=body, headers=headers, method=method
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        payload = response.read()
        return response.status, json.loads(payload or b"{}")


def timed(name, function):
    started = time.perf_counter()
    result = function()
    elapsed = time.perf_counter() - started
    print(f"  {name:<30} {elapsed:6.2f}s")
    return result, elapsed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--store", default="demo-store")
    parser.add_argument("--image", default=str(ROOT / "data" / "samples" / "bus.jpg"))
    args = parser.parse_args()
    total = 0.0

    print(f"Rehearsal against {args.base} ({args.store})")
    _, seconds = timed("health", lambda: call(args.base, "GET", "/api/health"))
    total += seconds

    (_, device), seconds = timed(
        "register device",
        lambda: call(args.base, "POST", "/api/devices/register", None, b"{}", "application/json"),
    )
    total += seconds
    token = device["token"]

    (_, session), seconds = timed(
        "start session",
        lambda: call(
            args.base,
            "POST",
            "/api/sessions",
            token,
            json.dumps({"store": args.store}).encode(),
            "application/json",
        ),
    )
    total += seconds
    session_id = session["session_id"]

    image = Path(args.image).read_bytes()
    (_, framed), seconds = timed(
        "one real frame (model load)",
        lambda: call(
            args.base,
            "POST",
            f"/api/sessions/{session_id}/frames",
            token,
            image,
            "image/jpeg",
        ),
    )
    total += seconds
    print(
        f"    detections: cart items={framed['cart']['item_count']}, "
        f"new events={len(framed['new_events'])}"
    )

    (_, products), seconds = timed(
        "read catalogue", lambda: call(args.base, "GET", f"/api/stores/{args.store}/catalogue", token)
    )
    total += seconds
    sku = products["products"][0]["sku_code"]

    (_, _), seconds = timed(
        "manual add",
        lambda: call(
            args.base,
            "POST",
            f"/api/sessions/{session_id}/manual-events",
            token,
            json.dumps({"sku_code": sku, "event_type": "ADD"}).encode(),
            "application/json",
        ),
    )
    total += seconds

    (_, _removed), seconds = timed(
        "manual remove",
        lambda: call(
            args.base,
            "POST",
            f"/api/sessions/{session_id}/manual-events",
            token,
            json.dumps({"sku_code": sku, "event_type": "REMOVE"}).encode(),
            "application/json",
        ),
    )
    total += seconds

    (_, added_again), seconds = timed(
        "manual add (again)",
        lambda: call(
            args.base,
            "POST",
            f"/api/sessions/{session_id}/manual-events",
            token,
            json.dumps({"sku_code": sku, "event_type": "ADD"}).encode(),
            "application/json",
        ),
    )
    total += seconds

    (_, closed), seconds = timed(
        "close",
        lambda: call(
            args.base, "POST", f"/api/sessions/{session_id}/close", token, b"", "application/json"
        ),
    )
    total += seconds

    (_, payment), seconds = timed(
        "fake payment",
        lambda: call(
            args.base, "POST", f"/api/sessions/{session_id}/payment", token, b"", "application/json"
        ),
    )
    total += seconds

    print(f"  {'TOTAL':<30} {total:6.2f}s")
    print(
        f"  cart qty after add/remove/add={added_again['cart']['item_count']}, "
        f"closed total={closed['bill']['total_paise']} paise "
        f"({closed['bill']['status']}), "
        f"payment={payment['payment']['provider']}/{payment['payment']['status']}"
    )
    if closed["session"]["status"] != "CLOSED":
        raise SystemExit("rehearsal failed: session did not close")
    if payment["payment"]["status"] != "SUCCEEDED":
        raise SystemExit("rehearsal failed: fake payment did not succeed")
    print("Rehearsal OK")


if __name__ == "__main__":
    main()

