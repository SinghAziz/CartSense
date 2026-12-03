"""The PRD §12 criteria that can be automated, one test per criterion.

Run the whole set with `pytest -q`. Criteria 7 (network interruption) and 9
(retailer monitoring) are scripted live steps in docs/demo-script.md.
"""

import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase

from carts.billing import compute_bill
from carts.models import CartLine, Device, ShoppingSession, Transaction
from carts.models import Exception as ReviewException
from carts.services import CartService
from catalogue.models import Product, Store
from dashboard.models import StoreRole
from ml.common import Event

User = get_user_model()


def event(sku="SKU-1", state="ACCEPTED", event_type="ADD", event_id=None):
    return Event(
        event_id=event_id or "E-" + uuid.uuid4().hex[:8],
        session_id="test",
        timestamp="2026-12-03T12:00:00+00:00",
        media_time_s=0.0,
        event_type=event_type,
        state=state,
        sku_id=sku,
        track_id=1,
        verification="BARCODE_VERIFIED" if state == "ACCEPTED" else "UNRESOLVED",
        detector_confidence=0.9,
        evidence="uat",
        dedupe_key=uuid.uuid4().hex,
        detector_label="bottle",
    )


def staff(username, role, store=None):
    user = User.objects.create_user(username, password="x")
    StoreRole.objects.create(user=user, role=role, store=store)
    return user


class UatTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Store A", slug="store-a")
        self.other = Store.objects.create(name="Store B", slug="store-b")
        self.water = Product.objects.create(
            store=self.store,
            sku_code="SKU-1",
            name="Water",
            price_paise=2000,
            tax_rate=5,
        )
        self.device, self.token = Device.register()

    def _auth(self):
        return {"HTTP_X_DEVICE_TOKEN": self.token}

    def _start(self):
        response = self.client.post(
            "/api/sessions", {"store": self.store.slug}, **self._auth()
        )
        self.assertEqual(response.status_code, 201)
        return ShoppingSession.objects.get(session_id=response.json()["session_id"])

    def _manual(self, session, event_type):
        return self.client.post(
            f"/api/sessions/{session.session_id}/manual-events",
            {"sku_code": "SKU-1", "event_type": event_type},
            content_type="application/json",
            **self._auth(),
        )

    # 1
    def test_uat_01_session_initialises_with_an_empty_cart(self):
        session = self._start()

        response = self.client.get(
            f"/api/sessions/{session.session_id}", **self._auth()
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["cart"]["item_count"], 0)
        self.assertEqual(response.json()["bill"]["total_paise"], 0)
        self.assertEqual(response.json()["session"]["status"], "OPEN")

    # 2
    def test_uat_02_an_item_is_added_to_the_cart(self):
        session = self._start()

        response = self._manual(session, "ADD")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["cart"]["lines"][0]["sku_code"], "SKU-1")
        self.assertEqual(response.json()["cart"]["lines"][0]["qty"], 1)

    # 3
    def test_uat_03_an_item_is_removed_from_the_cart(self):
        session = self._start()
        self._manual(session, "ADD")

        response = self._manual(session, "REMOVE")

        self.assertEqual(response.json()["cart"]["item_count"], 0)
        self.assertFalse(CartLine.objects.exists())

    # 4
    def test_uat_04_repeated_observations_do_not_double_count(self):
        session = self._start()
        CartService(session).submit(event(event_id="E-same"))
        CartService(session).submit(event(event_id="E-same"))
        CartService(session).submit(event())  # a genuinely new observation

        self.assertEqual(CartLine.objects.get().qty, 2)

    # 5
    def test_uat_05_pricing_uses_the_snapshot_and_the_tax_rate(self):
        session = self._start()
        self._manual(session, "ADD")
        before = compute_bill(session)

        self.water.price_paise = 9999
        self.water.save()

        bill = compute_bill(session)
        self.assertEqual(bill["total_paise"], 2100)
        self.assertEqual(bill["tax_paise"], 100)
        self.assertEqual(bill, before)

    # 6
    def test_uat_06_uncertain_recognition_is_flagged_not_billed(self):
        session = self._start()
        cart = CartService(session)
        cart.submit(event(state="NEEDS_REVIEW", sku=None))

        self.assertEqual(ReviewException.objects.count(), 1)
        self.assertEqual(CartLine.objects.count(), 0)
        self.assertEqual(compute_bill(session)["status"], "PROVISIONAL")

        reviewer = staff("reviewer", StoreRole.Role.STAFF, self.store)
        self.client.force_login(reviewer)
        self.client.post(
            f"/api/staff/exceptions/{ReviewException.objects.get().id}/resolve",
            {"action": "correct", "reason": "it was water", "sku_code": "SKU-1"},
            content_type="application/json",
        )

        self.assertEqual(compute_bill(session)["status"], "CONFIRMED_UNPAID")
        self.assertEqual(CartLine.objects.get().qty, 1)

    # 8
    def test_uat_08_checkout_is_blocked_until_the_question_is_answered(self):
        session = self._start()
        CartService(session).submit(event(state="NEEDS_REVIEW", sku=None))

        blocked = self.client.post(
            f"/api/sessions/{session.session_id}/close", **self._auth()
        )
        self.assertEqual(blocked.status_code, 409)
        self.assertFalse(Transaction.objects.exists())

        reviewer = staff("reviewer-8", StoreRole.Role.STAFF, self.store)
        self.client.force_login(reviewer)
        self.client.post(
            f"/api/staff/exceptions/{ReviewException.objects.get().id}/resolve",
            {"action": "reject", "reason": "false positive"},
            content_type="application/json",
        )
        self.client.logout()

        allowed = self.client.post(
            f"/api/sessions/{session.session_id}/close", **self._auth()
        )
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(Transaction.objects.get().total_paise, 0)

    # 10
    def test_uat_10_cross_store_access_is_denied(self):
        session = self._start()
        foreign_session = ShoppingSession.start(store=self.other, device=self.device)
        Product.objects.create(
            store=self.other, sku_code="SKU-1", name="B", price_paise=100
        )
        manager = staff("manager-a", StoreRole.Role.STORE_MANAGER, self.store)
        self.client.force_login(manager)

        self.assertEqual(
            self.client.get(
                f"/api/staff/sessions/{foreign_session.session_id}"
            ).status_code,
            404,
        )
        self.assertEqual(
            [
                s["session_id"]
                for s in self.client.get("/api/staff/sessions").json()["sessions"]
            ],
            [session.session_id],
        )
        self.assertEqual(
            {
                p["store"]
                for p in self.client.get("/api/staff/products").json()["products"]
            },
            {"store-a"},
        )
        self.assertNotIn(
            foreign_session.session_id,
            self.client.get("/api/staff/reports/sessions.csv").content.decode(),
        )
