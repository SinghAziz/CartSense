"""Exception retention and resolution: one crop, one answer, no double apply."""

import tempfile
from datetime import timedelta
from pathlib import Path

import cv2
import numpy as np
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from carts.crops import crop_jpeg
from carts.models import AuditLog, CartLine, Device, ShoppingSession
from carts.models import Exception as ReviewException
from carts.services import CartService
from catalogue.models import Product, Store
from ml.common import Event

TEMP_MEDIA = tempfile.mkdtemp()


def incoming(sku, state="NEEDS_REVIEW", event_type="ADD"):
    return Event(
        event_id="E-" + sku + str(timezone.now().timestamp()),
        session_id="test",
        timestamp="2026-12-03T12:00:00+00:00",
        media_time_s=0.0,
        event_type=event_type,
        state=state,
        sku_id=sku,
        track_id=1,
        verification="CLASS_ONLY",
        detector_confidence=0.9,
        evidence="test",
        dedupe_key=sku + str(timezone.now().timestamp()),
    )


@override_settings(CROPS_ROOT=TEMP_MEDIA)
class CropTests(TestCase):
    def test_crop_is_the_detected_box_not_the_whole_frame(self):
        frame = np.full((400, 400, 3), 200, dtype=np.uint8)  # light grey
        frame[100:200, 100:200] = (0, 0, 255)  # red box, BGR

        data = crop_jpeg(frame, (100, 100, 200, 200))
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)

        self.assertEqual(image.shape[:2], (200, 200))
        self.assertGreater(image[:, :, 2].mean(), 200)  # red
        self.assertLess(image[:, :, 0].mean(), 40)  # not the grey background

    def test_out_of_frame_boxes_are_clipped(self):
        frame = np.zeros((100, 100, 3), dtype=np.uint8)

        data = crop_jpeg(frame, (-20, -20, 500, 500))

        self.assertIsNotNone(data)
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        self.assertEqual(image.shape[:2], (200, 200))

    def test_empty_box_is_skipped(self):
        frame = np.zeros((100, 100, 3), dtype=np.uint8)

        self.assertIsNone(crop_jpeg(frame, (50, 50, 50, 50)))


@override_settings(CROPS_ROOT=TEMP_MEDIA)
class ExceptionTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Store", slug="store")
        self.water = Product.objects.create(
            store=self.store, sku_code="SKU-1001", name="Water", price_paise=2000
        )
        self.apple = Product.objects.create(
            store=self.store, sku_code="SKU-2001", name="Apple", price_paise=1000
        )
        device, self.token = Device.register()
        self.session = ShoppingSession.start(store=self.store, device=device)
        self.cart = CartService(self.session)
        from django.contrib.auth import get_user_model

        self.user = get_user_model().objects.create_user("staffer", password="x")
        from dashboard.models import StoreRole

        StoreRole.objects.create(
            user=self.user, store=self.store, role=StoreRole.Role.STAFF
        )

    def _unresolved(self, sku="SKU-1001", crop=b"jpeg-bytes"):
        event = incoming(sku)
        with self.captureOnCommitCallbacks(execute=True):
            self.cart.submit(event, crop_bytes=crop)
        return ReviewException.objects.get(event__event_id=event.event_id)

    def test_unresolved_event_opens_one_exception_with_one_crop(self):
        review = self._unresolved()

        self.assertEqual(review.status, ReviewException.Status.OPEN)
        self.assertTrue(review.crop)
        self.assertTrue((Path(TEMP_MEDIA) / review.crop).is_file())

    def test_a_second_submit_of_the_same_event_does_not_open_another_exception(self):
        event = incoming("SKU-1001")
        self.cart.submit(event)
        self.cart.submit(event)

        self.assertEqual(ReviewException.objects.count(), 1)

    def test_confirm_applies_the_cart_delta_and_records_who_answered(self):
        review = self._unresolved()
        self.client.login(username="staffer", password="x")

        response = self.client.post(
            f"/api/staff/exceptions/{review.id}/resolve",
            {"action": "confirm", "reason": "bottle is water"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(CartLine.objects.get().qty, 1)
        review.refresh_from_db()
        self.assertEqual(review.status, ReviewException.Status.RESOLVED)
        self.assertEqual(review.resolved_by, self.user)
        self.assertEqual(review.resolved_product, self.water)
        self.assertEqual(review.resolved_event_type, "ADD")
        self.assertTrue(AuditLog.objects.filter(action="MANUAL_CONFIRM").exists())

    def test_correct_changes_the_sku_and_the_bill(self):
        review = self._unresolved()
        self.client.login(username="staffer", password="x")

        response = self.client.post(
            f"/api/staff/exceptions/{review.id}/resolve",
            {"action": "correct", "reason": "it was an apple", "sku_code": "SKU-2001"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["session"]["cart"]["lines"][0]["sku_code"], "SKU-2001"
        )
        self.assertEqual(response.json()["session"]["bill"]["total_paise"], 1000)
        self.assertEqual(
            ReviewException.objects.get().resolution,
            ReviewException.Resolution.CORRECT,
        )

    def test_reject_leaves_the_cart_unchanged(self):
        review = self._unresolved()
        self.client.login(username="staffer", password="x")

        response = self.client.post(
            f"/api/staff/exceptions/{review.id}/resolve",
            {"action": "reject", "reason": "false positive"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(CartLine.objects.count(), 0)
        self.assertEqual(
            ReviewException.objects.get().status, ReviewException.Status.REJECTED
        )

    def test_a_blank_reason_is_rejected_server_side(self):
        review = self._unresolved()
        self.client.login(username="staffer", password="x")

        response = self.client.post(
            f"/api/staff/exceptions/{review.id}/resolve",
            {"action": "reject", "reason": "   "},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            ReviewException.objects.get().status, ReviewException.Status.OPEN
        )

    def test_resolving_twice_is_a_409_and_never_double_applies(self):
        review = self._unresolved()
        self.client.login(username="staffer", password="x")
        url = f"/api/staff/exceptions/{review.id}/resolve"

        first = self.client.post(url, {"action": "confirm", "reason": "yes"})
        second = self.client.post(url, {"action": "confirm", "reason": "yes again"})

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 409)
        self.assertEqual(CartLine.objects.get().qty, 1)

    def test_crop_endpoint_serves_the_stored_image(self):
        review = self._unresolved(crop=b"\xff\xd8\xff\xd9")
        self.client.login(username="staffer", password="x")

        response = self.client.get(f"/api/staff/exceptions/{review.id}/crop.jpg")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/jpeg")
        self.assertEqual(b"".join(response.streaming_content), b"\xff\xd8\xff\xd9")

    def test_queue_filters_open_and_resolved(self):
        self._unresolved("SKU-1001")
        self._unresolved("SKU-2001")
        self.client.login(username="staffer", password="x")
        first = ReviewException.objects.first()
        self.client.post(
            f"/api/staff/exceptions/{first.id}/resolve",
            {"action": "reject", "reason": "no"},
        )

        opened = self.client.get("/api/staff/exceptions?status=open").json()
        resolved = self.client.get("/api/staff/exceptions?status=resolved").json()

        self.assertEqual(len(opened["exceptions"]), 1)
        self.assertEqual(len(resolved["exceptions"]), 1)

    def test_a_device_token_cannot_resolve_exceptions(self):
        review = self._unresolved()

        response = self.client.post(
            f"/api/staff/exceptions/{review.id}/resolve",
            {"action": "reject", "reason": "no"},
            HTTP_X_DEVICE_TOKEN=self.token,
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            ReviewException.objects.get().status, ReviewException.Status.OPEN
        )


@override_settings(CROPS_ROOT=TEMP_MEDIA)
class PruneCropsTests(TestCase):
    def setUp(self):
        Store.objects.create(name="Store", slug="store")
        device, _ = Device.register()
        self.session = ShoppingSession.start(store=Store.objects.get(), device=device)

    def _resolved_exception(self, resolved_hours_ago, crop_name):
        product = Product.objects.create(
            store=Store.objects.get(),
            sku_code="SKU-" + crop_name,
            name="X",
            price_paise=100,
        )
        from carts.models import CartEvent

        event = CartEvent.objects.create(
            event_id="E-" + crop_name,
            session=self.session,
            event_type=CartEvent.Type.ADD,
            state=CartEvent.State.NEEDS_REVIEW,
            product=product,
            original_product=product,
            original_event_type="ADD",
        )
        path = Path(TEMP_MEDIA) / crop_name
        path.write_bytes(b"jpeg")
        return ReviewException.objects.create(
            event=event,
            reason="x",
            status=ReviewException.Status.RESOLVED,
            crop=crop_name,
            resolved_at=timezone.now() - timedelta(hours=resolved_hours_ago),
        )

    def test_old_resolved_crops_are_deleted_and_recent_ones_kept(self):
        old = self._resolved_exception(48, "old.jpg")
        fresh = self._resolved_exception(1, "fresh.jpg")

        call_command("prune_crops")

        old.refresh_from_db()
        fresh.refresh_from_db()
        self.assertFalse((Path(TEMP_MEDIA) / "old.jpg").exists())
        self.assertEqual(old.crop, "")
        self.assertIsNotNone(old.crop_deleted_at)
        self.assertTrue((Path(TEMP_MEDIA) / "fresh.jpg").exists())
        self.assertEqual(fresh.crop, "fresh.jpg")

    def test_daily_check_runs_the_prune(self):
        old = self._resolved_exception(48, "old2.jpg")

        call_command("daily_check")

        old.refresh_from_db()
        self.assertEqual(old.crop, "")
