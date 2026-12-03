"""Checkout: verify, freeze, and write one transaction. UAT 8 lives here."""

import uuid

from django.test import TestCase

from carts.billing import compute_bill
from carts.models import CartLine, Device, ShoppingSession, Transaction
from carts.models import Exception as ReviewException
from carts.services import CartError, CartService
from catalogue.models import Product, Store
from ml.common import Event


def incoming(sku="SKU-1001", state="ACCEPTED"):
    return Event(
        event_id="E-" + uuid.uuid4().hex[:8],
        session_id="test",
        timestamp="2026-12-03T12:00:00+00:00",
        media_time_s=0.0,
        event_type="ADD",
        state=state,
        sku_id=sku,
        track_id=1,
        verification="BARCODE_VERIFIED" if state == "ACCEPTED" else "CLASS_ONLY",
        detector_confidence=0.9,
        evidence="test",
        dedupe_key=uuid.uuid4().hex,
    )


class CheckoutTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Store", slug="store", currency="INR")
        self.water = Product.objects.create(
            store=self.store,
            sku_code="SKU-1001",
            name="Water",
            price_paise=2000,
            tax_rate=5,
        )
        self.device, self.token = Device.register()
        self.session = ShoppingSession.start(store=self.store, device=self.device)
        self.cart = CartService(self.session)

    def _auth(self):
        return {"HTTP_X_DEVICE_TOKEN": self.token}

    def _close(self):
        return self.client.post(
            f"/api/sessions/{self.session.session_id}/close", **self._auth()
        )

    def test_close_writes_a_transaction_equal_to_the_bill(self):
        self.cart.submit(incoming())
        expected = compute_bill(self.session)

        response = self._close()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["session"]["status"], ShoppingSession.CLOSED)
        record = Transaction.objects.get()
        self.assertEqual(record.total_paise, expected["total_paise"])
        self.assertEqual(record.subtotal_paise, expected["subtotal_paise"])
        self.assertEqual(record.tax_paise, expected["tax_paise"])
        self.assertEqual(record.verification_status, "CONFIRMED_UNPAID")

    def test_close_names_open_exceptions_and_writes_nothing(self):
        self.cart.submit(incoming(state="NEEDS_REVIEW"))

        response = self._close()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(len(response.json()["exceptions"]), 1)
        self.assertFalse(Transaction.objects.exists())
        self.assertEqual(ShoppingSession.objects.get().status, ShoppingSession.OPEN)

    def test_uat8_unresolved_event_blocks_close_until_it_is_answered(self):
        event = incoming(state="NEEDS_REVIEW")
        self.cart.submit(event)
        blocked = self._close()
        self.assertEqual(blocked.status_code, 409)

        from django.contrib.auth import get_user_model

        from dashboard.models import StoreRole

        staff = get_user_model().objects.create_user("staffer", password="x")
        StoreRole.objects.create(
            user=staff, store=self.store, role=StoreRole.Role.STAFF
        )
        self.client.force_login(staff)
        resolve = self.client.post(
            f"/api/staff/exceptions/{ReviewException.objects.get(event__session=self.session).id}/resolve",
            {"action": "confirm", "reason": "bottle of water"},
            content_type="application/json",
        )
        self.assertEqual(resolve.status_code, 200)
        self.client.logout()

        allowed = self._close()

        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.json()["transaction"]["total_paise"], 2100)

    def test_a_closed_session_refuses_every_cart_change(self):
        self.cart.submit(incoming())
        self._close()
        self.session.refresh_from_db()

        manual = self.client.post(
            f"/api/sessions/{self.session.session_id}/manual-events",
            {"sku_code": "SKU-1001", "event_type": "ADD"},
            content_type="application/json",
            **self._auth(),
        )

        self.assertEqual(manual.status_code, 409)
        with self.assertRaises(CartError):
            CartService(self.session).submit(incoming())
        with self.assertRaises(CartError):
            CartService(self.session).manual_event("ADD", self.water, "after close")
        self.assertEqual(CartLine.objects.get().qty, 1)

    def test_double_close_is_a_409(self):
        self._close()

        self.assertEqual(self._close().status_code, 409)
        self.assertEqual(Transaction.objects.count(), 1)

    def test_a_later_price_change_does_not_move_a_closed_transaction(self):
        self.cart.submit(incoming())
        self._close()
        closed_bill = compute_bill(self.session)

        self.water.price_paise = 9999
        self.water.save()

        self.assertEqual(compute_bill(self.session), closed_bill)
        self.assertEqual(Transaction.objects.get().total_paise, 2100)
