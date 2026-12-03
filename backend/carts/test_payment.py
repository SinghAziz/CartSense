"""Payment is a downstream component: one fake charge per closed transaction."""

import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase

from carts.billing import compute_bill
from carts.models import Device, Payment, ShoppingSession, Transaction
from carts.services import CartService
from catalogue.models import Product, Store
from dashboard.models import StoreRole
from ml.common import Event


class PaymentTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Store", slug="store")
        self.product = Product.objects.create(
            store=self.store, sku_code="SKU-1", name="Water", price_paise=2000
        )
        self.device, self.token = Device.register()
        self.session = ShoppingSession.start(store=self.store, device=self.device)
        CartService(self.session).submit(
            Event(
                event_id="E-" + uuid.uuid4().hex[:8],
                session_id=self.session.session_id,
                timestamp="2026-12-03T12:00:00+00:00",
                media_time_s=0.0,
                event_type="ADD",
                state="ACCEPTED",
                sku_id="SKU-1",
                track_id=1,
                verification="BARCODE_VERIFIED",
                detector_confidence=0.9,
                evidence="test",
                dedupe_key=uuid.uuid4().hex,
            )
        )

    def _auth(self):
        return {"HTTP_X_DEVICE_TOKEN": self.token}

    def _close(self):
        return self.client.post(
            f"/api/sessions/{self.session.session_id}/close", **self._auth()
        )

    def _pay(self):
        return self.client.post(
            f"/api/sessions/{self.session.session_id}/payment", **self._auth()
        )

    def test_a_payment_before_close_is_refused(self):
        response = self._pay()

        self.assertEqual(response.status_code, 409)
        self.assertFalse(Payment.objects.exists())

    def test_the_fake_provider_records_provider_amount_status_and_reference(self):
        self._close()

        response = self._pay()

        self.assertEqual(response.status_code, 201)
        body = response.json()["payment"]
        self.assertEqual(body["provider"], "fake")
        self.assertEqual(body["amount_paise"], 2000)
        self.assertEqual(body["status"], Payment.Status.SUCCEEDED)
        self.assertTrue(body["provider_ref"].startswith("FAKE-"))
        self.assertTrue(body["placeholder"])

    def test_two_initiates_charge_the_transaction_once(self):
        self._close()

        first = self._pay()
        second = self._pay()

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.json()["already_initiated"])
        self.assertEqual(Payment.objects.count(), 1)
        self.assertEqual(
            first.json()["payment"]["provider_ref"],
            second.json()["payment"]["provider_ref"],
        )

    def test_payment_status_never_moves_the_bill_or_transaction(self):
        self._close()
        record = Transaction.objects.get()
        before = compute_bill(self.session)
        self._pay()

        Payment.objects.update(status=Payment.Status.FAILED)

        record.refresh_from_db()
        self.assertEqual(record.total_paise, before["total_paise"])
        self.assertEqual(compute_bill(self.session), before)

    def test_the_dashboard_shows_payment_status(self):
        self._close()
        self._pay()
        manager = get_user_model().objects.create_user("manager", password="x")
        StoreRole.objects.create(
            user=manager, store=self.store, role=StoreRole.Role.STORE_MANAGER
        )
        self.client.force_login(manager)

        row = self.client.get("/api/staff/sessions").json()["sessions"][0]

        self.assertEqual(row["payment_status"], Payment.Status.SUCCEEDED)
        self.assertEqual(
            self.client.get(f"/api/staff/sessions/{self.session.session_id}").json()[
                "payment_status"
            ],
            Payment.Status.SUCCEEDED,
        )
