"""Dashboard numbers, the failure panel, session review and CSV export."""

import csv
import io
import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase

from carts.models import Device, ShoppingSession
from carts.services import CartService
from catalogue.models import Product, Store
from dashboard.models import StoreRole
from ml.common import Event


def event(sku="SKU-1", state="ACCEPTED", label="bottle", event_type="ADD"):
    return Event(
        event_id="E-" + uuid.uuid4().hex[:8],
        session_id="test",
        timestamp="2026-12-03T12:00:00+00:00",
        media_time_s=0.0,
        event_type=event_type,
        state=state,
        sku_id=sku,
        track_id=1,
        verification="BARCODE_VERIFIED" if state == "ACCEPTED" else "UNRESOLVED",
        detector_confidence=0.8,
        evidence="test",
        dedupe_key=uuid.uuid4().hex,
        detector_label=label,
    )


class OverviewTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Store", slug="store")
        self.product = Product.objects.create(
            store=self.store, sku_code="SKU-1", name="Water", price_paise=2000
        )
        device, self.token = Device.register()
        self.open = ShoppingSession.start(store=self.store, device=device)
        self.closed = ShoppingSession.start(store=self.store, device=device)
        cart = CartService(self.open)
        cart.submit(event())
        cart.submit(event(state="NEEDS_REVIEW", label="bottle"))
        cart.submit(event(state="NEEDS_REVIEW", label="bottle"))
        cart.submit(event(state="NEEDS_REVIEW", label="banana", sku=None))
        CartService(self.closed).submit(event())
        self.client.post(
            f"/api/sessions/{self.closed.session_id}/close",
            HTTP_X_DEVICE_TOKEN=self.token,
        )
        self.manager = get_user_model().objects.create_user("manager", password="x")
        StoreRole.objects.create(
            user=self.manager, store=self.store, role=StoreRole.Role.STORE_MANAGER
        )
        self.client.force_login(self.manager)

    def test_counts_match_the_rows(self):
        body = self.client.get("/api/staff/overview").json()

        self.assertEqual(body["open_sessions"], 1)
        self.assertEqual(body["closed_sessions"], 1)
        self.assertEqual(body["open_exceptions"], 3)
        self.assertEqual(body["closed_transactions"], 1)

    def test_failures_are_grouped_by_detector_label(self):
        body = self.client.get("/api/staff/overview").json()

        counts = {row["label"]: row["count"] for row in body["failures_by_label"]}
        self.assertEqual(counts["bottle"], 2)
        self.assertEqual(counts["banana"], 1)

    def test_session_review_returns_events_and_audit_in_order(self):
        body = self.client.get(f"/api/staff/sessions/{self.open.session_id}").json()

        self.assertEqual(len(body["events"]), 4)
        self.assertEqual(body["events"][0]["state"], "ACCEPTED")
        self.assertTrue(
            any(entry["action"] == "EVENT_RECEIVED" for entry in body["audit"])
        )
        self.assertEqual(body["bill"]["status"], "PROVISIONAL")

    def test_csv_has_one_row_per_session_with_the_expected_columns(self):
        response = self.client.get("/api/staff/reports/sessions.csv")

        self.assertEqual(response["Content-Type"], "text/csv")
        rows = list(csv.DictReader(io.StringIO(response.content.decode())))
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            set(rows[0]),
            {
                "session_id",
                "store",
                "status",
                "started_at",
                "closed_at",
                "total_paise",
                "bill_status",
                "exception_count",
                "payment_status",
            },
        )
        closed = next(row for row in rows if row["status"] == "CLOSED")
        self.assertEqual(closed["total_paise"], "2000")
        self.assertEqual(closed["store"], "store")
