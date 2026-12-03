"""The frame endpoint: one JPEG in, cart and events out, no shared session state."""

import cv2
import numpy as np
from django.test import TestCase
from unittest.mock import patch

from carts.models import CartLine, Device, ShoppingSession
from carts.perception import SessionRunner, registry
from carts.views import MAX_FRAME_BYTES
from catalogue.models import Product, ProductBarcode, ProductDetectorClass, Store
from ml.common import BarcodeRead, Detection
from ml.setup import load_config


def jpeg_bytes(width=640, height=480):
    image = np.zeros((height, width, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    return encoded.tobytes()


class FakeDetector:
    """Replays a fixed list of bounding boxes, one frame at a time."""

    model_id = "fake"

    def __init__(self, boxes):
        self.boxes = list(boxes)

    def detect(self, _frame):
        if not self.boxes:
            return []
        box = self.boxes.pop(0)
        return [Detection(tuple(map(float, box)), 0, "bottle", 0.9, model_id="fake")]


class FakeDecoder:
    def __init__(self, value):
        self.value = value
        self.box = (250.0, 40.0, 350.0, 60.0)

    def decode(self, _frame):
        return [BarcodeRead(self.value, "EAN13", self.box)]


class FrameEndpointTests(TestCase):
    def setUp(self):
        registry.clear()
        self.store = Store.objects.create(name="Store", slug="store", currency="INR")
        self.product = Product.objects.create(
            store=self.store, sku_code="SKU-1001", name="Water", price_paise=2000
        )
        ProductBarcode.objects.create(product=self.product, barcode="8901234567890")
        ProductDetectorClass.objects.create(product=self.product, label="bottle")
        self.device, self.token = Device.register()
        self.session = ShoppingSession.start(store=self.store, device=self.device)

    def tearDown(self):
        registry.clear()

    def _auth(self):
        return {"HTTP_X_DEVICE_TOKEN": self.token}

    def _post(self, body=None):
        return self.client.post(
            f"/api/sessions/{self.session.session_id}/frames",
            body if body is not None else jpeg_bytes(),
            content_type="image/jpeg",
            **self._auth(),
        )

    def _runner(self, boxes, value="8901234567890"):
        return SessionRunner(
            self.session,
            load_config(),
            FakeDetector(boxes),
            FakeDecoder(value),
        )

    def test_frames_carry_an_item_into_the_cart(self):
        # Three confirmed frames outside the cart zone, then three inside.
        runner = self._runner(
            [(0, 0, 400, 100), (40, 0, 440, 100), (80, 0, 480, 100)]
            + [(140, 0, 540, 100), (180, 0, 580, 100), (220, 0, 620, 100)]
        )
        with patch("carts.perception.build_runner", return_value=runner):
            bodies = [self._post().json() for _ in range(6)]

        self.assertEqual(bodies[-1]["cart"]["item_count"], 1)
        self.assertEqual(bodies[-1]["cart"]["lines"][0]["sku_code"], "SKU-1001")
        self.assertEqual(
            [event["event_type"] for event in bodies[-1]["new_events"]], ["ADD"]
        )
        self.assertTrue(bodies[-1]["new_events"][0]["applied"])
        self.assertEqual(CartLine.objects.get().qty, 1)
        self.assertIsNotNone(ShoppingSession.objects.get().last_frame_at)

    def test_two_sessions_do_not_share_tracker_or_cart_state(self):
        other = ShoppingSession.start(store=self.store, device=self.device)
        boxes = [(0, 0, 400, 100), (40, 0, 440, 100), (80, 0, 480, 100)]
        boxes += [(140, 0, 540, 100), (180, 0, 580, 100), (220, 0, 620, 100)]
        runner_a = self._runner(boxes)
        runner_b = SessionRunner(
            other, load_config(), FakeDetector([]), FakeDecoder("8901234567890")
        )
        assert runner_a.tracker is not runner_b.tracker
        assert runner_a.inventory is not runner_b.inventory
        assert runner_a.engine is not runner_b.engine

        with patch(
            "carts.perception.build_runner",
            side_effect=lambda session: (
                runner_a if session.session_id == self.session.session_id else runner_b
            ),
        ):
            for _ in range(6):
                self._post()
            second = self.client.post(
                f"/api/sessions/{other.session_id}/frames",
                jpeg_bytes(),
                content_type="image/jpeg",
                **self._auth(),
            )

        self.assertEqual(CartLine.objects.filter(session=self.session).count(), 1)
        self.assertEqual(CartLine.objects.filter(session=other).count(), 0)
        self.assertEqual(second.json()["cart"]["item_count"], 0)

    def test_first_frame_creates_the_runner_lazily_and_close_evicts_it(self):
        runner = self._runner([(0, 0, 10, 10), (0, 0, 10, 10), (0, 0, 10, 10)])
        built = []
        with patch(
            "carts.perception.build_runner",
            side_effect=lambda session: built.append(session) or runner,
        ):
            self._post()
            self._post()

        self.assertEqual(len(built), 1)
        self.assertIs(registry.get(self.session), runner)

        registry.evict(self.session.session_id)
        self.assertIsNot(registry.get(self.session), runner)

    def test_malformed_frame_is_a_400_not_a_500(self):
        response = self._post(b"this is not an image")

        self.assertEqual(response.status_code, 400)

    def test_oversized_frame_is_rejected_before_decoding(self):
        response = self._post(b"\0" * (MAX_FRAME_BYTES + 1))

        self.assertEqual(response.status_code, 400)
        self.assertIn("exceeds", response.json()["detail"])

    def test_a_small_file_with_too_many_pixels_is_rejected(self):
        response = self._post(jpeg_bytes(2000, 1200))

        self.assertEqual(response.status_code, 400)
        self.assertIn("pixels", response.json()["detail"])

    def test_one_lock_per_session_and_a_distinct_one_for_another(self):
        self.assertIs(
            registry.session_lock(self.session.session_id),
            registry.session_lock(self.session.session_id),
        )
        self.assertIsNot(
            registry.session_lock(self.session.session_id),
            registry.session_lock("S-another"),
        )

    def test_empty_body_is_a_400(self):
        self.assertEqual(self._post(b"").status_code, 400)

    def test_closed_session_refuses_frames(self):
        self.session.close()

        response = self._post()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["session_status"], "CLOSED")

    def test_another_device_cannot_post_frames(self):
        session = ShoppingSession.start(store=self.store, device=self.device)
        _, other_token = Device.register()

        response = self.client.post(
            f"/api/sessions/{session.session_id}/frames",
            jpeg_bytes(),
            content_type="image/jpeg",
            HTTP_X_DEVICE_TOKEN=other_token,
        )

        self.assertEqual(response.status_code, 404)

    def test_session_detail_returns_cart_and_exceptions(self):
        response = self.client.get(
            f"/api/sessions/{self.session.session_id}", **self._auth()
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["cart"], {"lines": [], "item_count": 0})
        self.assertEqual(response.json()["exceptions"], [])

    def test_manual_add_applies_to_the_cart(self):
        response = self.client.post(
            f"/api/sessions/{self.session.session_id}/manual-events",
            {"sku_code": "SKU-1001", "event_type": "ADD"},
            content_type="application/json",
            **self._auth(),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["cart"]["item_count"], 1)

    def test_manual_event_rejects_an_unknown_sku_and_bad_type(self):
        url = f"/api/sessions/{self.session.session_id}/manual-events"
        unknown = self.client.post(
            url,
            {"sku_code": "SKU-GHOST", "event_type": "ADD"},
            content_type="application/json",
            **self._auth(),
        )
        bad_type = self.client.post(
            url,
            {"sku_code": "SKU-1001", "event_type": "UNKNOWN"},
            content_type="application/json",
            **self._auth(),
        )

        self.assertEqual(unknown.status_code, 400)
        self.assertEqual(bad_type.status_code, 400)
        self.assertEqual(CartLine.objects.count(), 0)

    def test_close_is_blocked_while_an_exception_is_open(self):
        from carts.services import CartService
        from ml.common import Event

        CartService(self.session).submit(
            Event(
                event_id="E-review",
                session_id=self.session.session_id,
                timestamp="2026-12-03T12:00:00+00:00",
                media_time_s=0.0,
                event_type="ADD",
                state="NEEDS_REVIEW",
                sku_id="SKU-1001",
                track_id=1,
                verification="CLASS_ONLY",
                detector_confidence=0.5,
                evidence="one bottle",
                dedupe_key="k",
            )
        )

        response = self.client.post(
            f"/api/sessions/{self.session.session_id}/close", **self._auth()
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(len(response.json()["exceptions"]), 1)
        self.assertEqual(ShoppingSession.objects.get().status, ShoppingSession.OPEN)

    def test_close_succeeds_and_evicts_the_runner(self):
        runner = self._runner([])
        with patch("carts.perception.build_runner", return_value=runner):
            self._post()

        response = self.client.post(
            f"/api/sessions/{self.session.session_id}/close", **self._auth()
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["closed"])
        self.assertEqual(response.json()["session"]["status"], ShoppingSession.CLOSED)
        self.assertEqual(registry._runners, {})

    def test_session_events_are_listed_in_order(self):
        self.client.post(
            f"/api/sessions/{self.session.session_id}/manual-events",
            {"sku_code": "SKU-1001", "event_type": "ADD"},
            content_type="application/json",
            **self._auth(),
        )

        response = self.client.get(
            f"/api/sessions/{self.session.session_id}/events", **self._auth()
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["events"]), 1)
        self.assertEqual(response.json()["events"][0]["state"], "ACCEPTED")


class StoreListTests(TestCase):
    def test_store_list_is_public_and_counts_active_products(self):
        store = Store.objects.create(name="Store", slug="store")
        Product.objects.create(
            store=store, sku_code="SKU-1", name="Water", price_paise=100
        )
        Product.objects.create(
            store=store,
            sku_code="SKU-2",
            name="Gone",
            price_paise=100,
            active=False,
        )

        response = self.client.get("/api/stores")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["stores"][0]["active_products"], 1)
