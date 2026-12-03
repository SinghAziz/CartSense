"""Cart rules, ported from the in-memory prototype and checked against the ORM.

The properties under test are the ones the bill depends on: duplicates never
double-count, a removal never goes negative, nothing unresolved reaches the cart,
and a person's correction is recorded without erasing what the camera claimed.
"""

import uuid

from django.test import TestCase

from carts.billing import open_exceptions
from carts.models import AuditLog, CartEvent, CartLine, ShoppingSession
from carts.models import Exception as ReviewException
from carts.services import CartError, CartService
from catalogue.models import Product, Store
from ml.common import Event


def item_counts(cart):
    return {
        line.product.sku_code: line.qty
        for line in CartLine.objects.filter(session=cart.session)
    }


def incoming(
    sku="SKU-1001",
    event_type="ADD",
    state="ACCEPTED",
    event_id=None,
    dedupe_key=None,
    verification="BARCODE_VERIFIED",
):
    return Event(
        event_id=event_id or "E-" + uuid.uuid4().hex[:8],
        session_id="test",
        timestamp="2026-12-03T12:00:00+00:00",
        media_time_s=0.0,
        event_type=event_type,
        state=state,
        sku_id=sku,
        track_id=1,
        verification=verification,
        detector_confidence=0.9,
        evidence="synthetic test",
        dedupe_key=dedupe_key or uuid.uuid4().hex,
    )


class CartTestBase(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Store", slug="store", currency="INR")
        self.water = Product.objects.create(
            store=self.store, sku_code="SKU-1001", name="Water", price_paise=2000
        )
        self.apple = Product.objects.create(
            store=self.store, sku_code="SKU-2001", name="Apple", price_paise=1000
        )
        self.other_store = Store.objects.create(name="Other", slug="other")
        self.foreign = Product.objects.create(
            store=self.other_store, sku_code="SKU-1001", name="Water", price_paise=9999
        )
        from carts.models import Device

        device, _ = Device.register()
        self.session = ShoppingSession.start(store=self.store, device=device)
        self.cart = CartService(self.session)


class AdditionAndRemovalTests(CartTestBase):
    def test_accepted_add_creates_a_line(self):
        self.assertTrue(self.cart.submit(incoming()))
        self.assertEqual(item_counts(self.cart), {"SKU-1001": 1})

    def test_second_add_increments_the_same_line(self):
        self.cart.submit(incoming())
        self.cart.submit(incoming())

        self.assertEqual(CartLine.objects.count(), 1)
        self.assertEqual(item_counts(self.cart), {"SKU-1001": 2})

    def test_removal_reduces_quantity(self):
        self.cart.submit(incoming())
        self.cart.submit(incoming())
        self.assertTrue(self.cart.submit(incoming(event_type="REMOVE")))

        self.assertEqual(item_counts(self.cart), {"SKU-1001": 1})

    def test_removal_of_the_last_item_deletes_the_line(self):
        self.cart.submit(incoming())
        self.cart.submit(incoming(event_type="REMOVE"))

        self.assertEqual(item_counts(self.cart), {})

    def test_removal_beyond_the_cart_is_held_not_negative(self):
        self.assertFalse(self.cart.submit(incoming(event_type="REMOVE")))

        self.assertEqual(item_counts(self.cart), {})
        event = CartEvent.objects.get()
        self.assertEqual(event.state, CartEvent.State.NEEDS_REVIEW)
        self.assertEqual(open_exceptions(self.session).count(), 1)

    def test_unknown_sku_is_recorded_but_never_priced_into_the_cart(self):
        self.assertFalse(self.cart.submit(incoming(sku="SKU-GHOST")))

        self.assertEqual(item_counts(self.cart), {})
        self.assertIsNone(CartEvent.objects.get().product_id)
        self.assertEqual(open_exceptions(self.session).count(), 1)


class DuplicateTests(CartTestBase):
    def test_same_event_id_is_applied_once(self):
        event = incoming(event_id="E-same")
        self.assertTrue(self.cart.submit(event))
        self.assertFalse(self.cart.submit(event))

        self.assertEqual(item_counts(self.cart), {"SKU-1001": 1})

    def test_duplicate_dedupe_key_is_ignored(self):
        self.cart.submit(incoming(dedupe_key="k1"))
        self.cart.submit(incoming(dedupe_key="k1"))

        self.assertEqual(item_counts(self.cart), {"SKU-1001": 1})
        self.assertTrue(AuditLog.objects.filter(action="DUPLICATE_IGNORED").exists())

    def test_reapplying_an_applied_event_changes_nothing(self):
        self.cart.submit(incoming())
        row = CartEvent.objects.get()

        self.assertFalse(self.cart._apply(row))
        self.assertEqual(item_counts(self.cart), {"SKU-1001": 1})

    def test_rejected_event_never_touches_the_cart(self):
        self.cart.submit(incoming(state="REJECTED"))

        self.assertEqual(item_counts(self.cart), {})
        self.assertEqual(
            CartEvent.objects.get().processing_status,
            CartEvent.Processing.DISCARDED,
        )


class PriceSnapshotTests(CartTestBase):
    def test_line_keeps_the_price_in_force_when_it_was_created(self):
        self.cart.submit(incoming())
        self.water.price_paise = 3500
        self.water.save()

        self.cart.submit(incoming())

        line = CartLine.objects.get()
        self.assertEqual(line.qty, 2)
        self.assertEqual(line.unit_price_paise, 2000)
        self.assertEqual(self.water.price_history.count(), 2)


class ReviewTests(CartTestBase):
    def _unresolved(self):
        event = incoming(sku=None, state="NEEDS_REVIEW", verification="UNRESOLVED")
        self.cart.submit(event)
        return event.event_id

    def test_unresolved_event_opens_exactly_one_exception(self):
        event_id = self._unresolved()

        self.assertEqual(item_counts(self.cart), {})
        self.assertEqual(ReviewException.objects.count(), 1)
        review = ReviewException.objects.get()
        self.assertEqual(review.event.event_id, event_id)
        self.assertEqual(review.status, ReviewException.Status.OPEN)

    def test_confirming_a_correction_applies_the_chosen_product(self):
        event_id = self._unresolved()

        self.assertTrue(
            self.cart.confirm(
                event_id, "operator saw sparkling water", product=self.apple
            )
        )

        self.assertEqual(item_counts(self.cart), {"SKU-2001": 1})
        review = ReviewException.objects.get()
        self.assertEqual(review.status, ReviewException.Status.RESOLVED)
        self.assertEqual(review.resolution, ReviewException.Resolution.CORRECT)
        self.assertEqual(review.resolved_product, self.apple)

    def test_correction_preserves_what_the_camera_claimed(self):
        event_id = self._unresolved()
        self.cart.confirm(event_id, "it was an apple", product=self.apple)

        row = CartEvent.objects.get(event_id=event_id)
        self.assertIsNone(row.original_product_id)
        self.assertEqual(row.original_event_type, "ADD")
        self.assertEqual(row.event_type, "ADD")
        self.assertEqual(row.product, self.apple)
        self.assertEqual(row.resolution, CartEvent.Resolution.MANUAL)

    def test_confirming_an_abstention_counts_as_a_correction(self):
        """The camera claimed nothing, so any answer differs from its claim."""
        event_id = self._unresolved()
        self.cart.confirm(event_id, "yes, water", product=self.water)

        self.assertEqual(
            ReviewException.objects.get().resolution,
            ReviewException.Resolution.CORRECT,
        )

    def test_confirming_the_cameras_own_guess_is_recorded_as_confirm(self):
        event = incoming(
            sku="SKU-1001", state="NEEDS_REVIEW", verification="CLASS_ONLY"
        )
        self.cart.submit(event)

        self.cart.confirm(event.event_id, "yes, that bottle", product=self.water)

        self.assertEqual(
            ReviewException.objects.get().resolution,
            ReviewException.Resolution.CONFIRM,
        )

    def test_confirm_writes_an_audit_row_with_the_reason(self):
        event_id = self._unresolved()
        self.cart.confirm(event_id, "operator saw the bottle", product=self.water)

        entry = AuditLog.objects.get(action="MANUAL_CONFIRM")
        self.assertEqual(entry.detail["reason"], "operator saw the bottle")
        self.assertEqual(entry.detail["new_product"], "SKU-1001")

    def test_confirm_refuses_a_product_from_another_store(self):
        event_id = self._unresolved()

        with self.assertRaises(CartError):
            self.cart.confirm(event_id, "x", product=self.foreign)

    def test_confirm_requires_a_reason(self):
        event_id = self._unresolved()

        with self.assertRaises(CartError):
            self.cart.confirm(event_id, "   ", product=self.water)

    def test_confirm_refuses_an_event_that_is_not_awaiting_review(self):
        self.cart.submit(incoming())

        with self.assertRaises(CartError):
            self.cart.confirm(CartEvent.objects.get().event_id, "x")

    def test_reject_leaves_the_cart_alone_and_records_the_reason(self):
        event_id = self._unresolved()

        self.cart.reject(event_id, "false positive")

        self.assertEqual(item_counts(self.cart), {})
        self.assertEqual(
            ReviewException.objects.get().status, ReviewException.Status.REJECTED
        )
        self.assertTrue(AuditLog.objects.filter(action="MANUAL_REJECT").exists())

    def test_manual_event_is_a_confirmed_add(self):
        self.cart.manual_event("ADD", self.water, "operator added it by hand")

        self.assertEqual(item_counts(self.cart), {"SKU-1001": 1})
        row = CartEvent.objects.get()
        self.assertEqual(row.verification, "MANUAL")
        self.assertEqual(row.processing_status, CartEvent.Processing.APPLIED)
