"""Bill arithmetic, snapshot pricing, and provisional status."""

import uuid

from django.test import TestCase

from carts.billing import compute_bill
from carts.models import CartLine, Device, ShoppingSession
from carts.services import CartService
from catalogue.models import Product, Store
from ml.common import Event


def incoming(sku, event_type="ADD", state="ACCEPTED"):
    return Event(
        event_id="E-" + uuid.uuid4().hex[:8],
        session_id="test",
        timestamp="2026-12-03T12:00:00+00:00",
        media_time_s=0.0,
        event_type=event_type,
        state=state,
        sku_id=sku,
        track_id=1,
        verification="BARCODE_VERIFIED",
        detector_confidence=0.9,
        evidence="test",
        dedupe_key=uuid.uuid4().hex,
    )


class BillTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Store", slug="store", currency="INR")
        self.water = Product.objects.create(
            store=self.store,
            sku_code="SKU-1001",
            name="Water",
            price_paise=2000,
            tax_rate=5,
        )
        self.apple = Product.objects.create(
            store=self.store,
            sku_code="SKU-2001",
            name="Apple",
            price_paise=1000,
            tax_rate=0,
        )
        device, self.token = Device.register()
        self.session = ShoppingSession.start(store=self.store, device=device)
        self.cart = CartService(self.session)

    def _line(self, product, qty, unit_price_paise, tax_rate):
        return CartLine.objects.create(
            session=self.session,
            product=product,
            qty=qty,
            unit_price_paise=unit_price_paise,
            tax_rate=tax_rate,
            name_snapshot=product.name,
        )

    def test_hand_computed_totals_are_integer_paise(self):
        self._line(self.water, 2, 2000, 5)
        self._line(self.apple, 1, 1000, 0)

        bill = compute_bill(self.session)

        self.assertEqual(bill["subtotal_paise"], 5000)
        self.assertEqual(bill["tax_paise"], 200)
        self.assertEqual(bill["total_paise"], 5200)
        self.assertEqual(bill["currency"], "INR")
        self.assertEqual(bill["status"], "CONFIRMED_UNPAID")
        water = next(line for line in bill["lines"] if line["sku_code"] == "SKU-1001")
        self.assertEqual(water["unit_price_paise"], 2000)
        self.assertEqual(water["tax_paise"], 200)
        self.assertEqual(water["line_total_paise"], 4000)

    def test_tax_rounds_half_up_once_per_line(self):
        self._line(self.water, 1, 1999, 5)  # 99.95 paise -> 100

        self.assertEqual(compute_bill(self.session)["tax_paise"], 100)

    def test_a_price_change_after_the_line_exists_does_not_move_the_bill(self):
        self.cart.submit(incoming("SKU-1001"))
        before = compute_bill(self.session)

        self.water.price_paise = 9900
        self.water.save()

        self.assertEqual(compute_bill(self.session), before)
        self.assertEqual(before["total_paise"], 2100)

    def test_an_open_exception_makes_the_bill_provisional(self):
        self._line(self.apple, 1, 1000, 0)
        event = incoming("SKU-2001", state="NEEDS_REVIEW")
        self.cart.submit(event)

        bill = compute_bill(self.session)

        self.assertEqual(bill["status"], "PROVISIONAL")
        self.assertEqual(bill["unresolved_events"], [event.event_id])
        self.assertEqual(bill["total_paise"], 1000)
        self.assertIn("need review", bill["warnings"][0])

    def test_resolving_the_last_exception_returns_the_bill_to_confirmed(self):
        event = incoming("SKU-2001", state="NEEDS_REVIEW")
        self.cart.submit(event)
        self.assertEqual(compute_bill(self.session)["status"], "PROVISIONAL")

        self.cart.confirm(event.event_id, "it is an apple", product=self.apple)

        self.assertEqual(compute_bill(self.session)["status"], "CONFIRMED_UNPAID")

    def test_an_empty_cart_is_a_zero_bill(self):
        bill = compute_bill(self.session)

        self.assertEqual(bill["lines"], [])
        self.assertEqual(bill["total_paise"], 0)
        self.assertEqual(bill["status"], "CONFIRMED_UNPAID")

    def test_frame_and_detail_responses_carry_the_bill(self):
        self._line(self.water, 1, 2000, 5)

        response = self.client.get(
            f"/api/sessions/{self.session.session_id}",
            HTTP_X_DEVICE_TOKEN=self.token,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["bill"]["total_paise"], 2100)
