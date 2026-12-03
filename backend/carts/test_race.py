"""A close and a frame must never interleave their cart writes."""

import threading
from unittest.mock import patch

import cv2
import numpy as np
from django.test import Client, TransactionTestCase

from carts.models import Device, ShoppingSession
from carts.perception import FrameResult, registry
from catalogue.models import Product, ProductBarcode, ProductDetectorClass, Store


def jpeg_bytes(width=640, height=480):
    ok, encoded = cv2.imencode(".jpg", np.zeros((height, width, 3), dtype=np.uint8))
    assert ok
    return encoded.tobytes()


class BlockingRunner:
    def __init__(self, started, release):
        self.started = started
        self.release = release

    def process(self, frame):
        self.started.set()
        self.release.wait(5)
        return FrameResult(events=[], frame=frame, bboxes={})


class CloseFrameSerializationTests(TransactionTestCase):
    def setUp(self):
        registry.clear()
        store = Store.objects.create(name="Store", slug="store")
        product = Product.objects.create(
            store=store, sku_code="SKU-1", name="Water", price_paise=100
        )
        ProductBarcode.objects.create(product=product, barcode="8901234567890")
        ProductDetectorClass.objects.create(product=product, label="bottle")
        self.device, self.token = Device.register()
        self.session = ShoppingSession.start(store=store, device=self.device)

    def tearDown(self):
        registry.clear()

    def test_close_waits_for_a_frame_already_processing(self):
        started = threading.Event()
        release = threading.Event()
        results = {}
        frame_url = f"/api/sessions/{self.session.session_id}/frames"
        close_url = f"/api/sessions/{self.session.session_id}/close"

        def post_frame():
            results["frame"] = Client().post(
                frame_url,
                jpeg_bytes(),
                content_type="image/jpeg",
                HTTP_X_DEVICE_TOKEN=self.token,
            )

        def post_close():
            results["close"] = Client().post(close_url, HTTP_X_DEVICE_TOKEN=self.token)

        with patch(
            "carts.perception.build_runner",
            return_value=BlockingRunner(started, release),
        ):
            frame_thread = threading.Thread(target=post_frame)
            frame_thread.start()
            self.assertTrue(started.wait(5), "the frame never started")

            self.assertTrue(
                registry.session_lock(self.session.session_id).locked(),
                "the frame must hold the session lock while it processes",
            )
            close_thread = threading.Thread(target=post_close)
            close_thread.start()
            close_thread.join(0.4)
            self.assertTrue(
                close_thread.is_alive(),
                "close must wait for the in-flight frame, not freeze an older bill",
            )

            release.set()
            frame_thread.join(5)
            close_thread.join(5)

        self.assertEqual(results["frame"].status_code, 200)
        self.assertEqual(results["close"].status_code, 200)
        self.assertEqual(ShoppingSession.objects.get().status, ShoppingSession.CLOSED)
