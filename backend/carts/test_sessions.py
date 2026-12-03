"""Device identity and session ownership.

The security property under test: a token speaks only for its own device, and a
staff session cannot act as a phone.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase

from carts.models import Device, ShoppingSession, hash_token
from catalogue.models import Product, Store


class RegistrationTests(TestCase):
    def test_register_returns_a_token_and_stores_only_its_hash(self):
        response = self.client.post(
            "/api/devices/register",
            {"app_version": "0.1.0"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)
        body = response.json()
        device = Device.objects.get(device_id=body["device_id"])
        self.assertEqual(device.app_version, "0.1.0")
        self.assertEqual(device.token_hash, hash_token(body["token"]))
        self.assertNotEqual(device.token_hash, body["token"])

    def test_token_lookup_rejects_a_wrong_token(self):
        _, token = Device.register()
        self.assertIsNotNone(Device.by_token(token))
        self.assertIsNone(Device.by_token(token + "x"))
        self.assertIsNone(Device.by_token(""))


class SessionTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(
            name="Store A", slug="store-a", currency="INR"
        )
        Product.objects.create(
            store=self.store, sku_code="SKU-1", name="Water", price_paise=2000
        )
        self.device, self.token = Device.register()

    def _auth(self, token=None):
        return {"HTTP_X_DEVICE_TOKEN": token or self.token}

    def test_device_creates_a_session_for_a_store(self):
        response = self.client.post(
            "/api/sessions", {"store": "store-a"}, **self._auth()
        )

        self.assertEqual(response.status_code, 201)
        body = response.json()
        session = ShoppingSession.objects.get(session_id=body["session_id"])
        self.assertEqual(session.store, self.store)
        self.assertEqual(session.device, self.device)
        self.assertEqual(body["catalogue"]["product_count"], 1)

    def test_session_needs_a_device_token(self):
        response = self.client.post("/api/sessions", {"store": "store-a"})
        self.assertIn(response.status_code, (401, 403))

    def test_invalid_token_is_rejected(self):
        response = self.client.post(
            "/api/sessions", {"store": "store-a"}, **self._auth("nonsense")
        )
        self.assertIn(response.status_code, (401, 403))

    def test_staff_session_cannot_act_as_a_phone(self):
        get_user_model().objects.create_user("staffer", password="x")
        self.client.login(username="staffer", password="x")

        response = self.client.post("/api/sessions", {"store": "store-a"})

        self.assertEqual(response.status_code, 403)

    def test_unknown_store_is_rejected(self):
        response = self.client.post(
            "/api/sessions", {"store": "nowhere"}, **self._auth()
        )
        self.assertEqual(response.status_code, 400)

    def test_empty_catalogue_store_is_rejected(self):
        empty = Store.objects.create(name="Empty", slug="empty")
        response = self.client.post(
            "/api/sessions", {"store": empty.slug}, **self._auth()
        )
        self.assertEqual(response.status_code, 409)

    def test_one_device_cannot_read_another_devices_session(self):
        session = ShoppingSession.start(store=self.store, device=self.device)
        other_device, other_token = Device.register()

        mine = self.client.get(f"/api/sessions/{session.session_id}", **self._auth())
        theirs = self.client.get(
            f"/api/sessions/{session.session_id}", **self._auth(other_token)
        )

        self.assertEqual(mine.status_code, 200)
        self.assertEqual(theirs.status_code, 404)
        self.assertNotEqual(session.device_id, other_device.id)

    def test_catalogue_endpoint_requires_a_device(self):
        response = self.client.get("/api/stores/store-a/catalogue")
        self.assertIn(response.status_code, (401, 403))

        response = self.client.get("/api/stores/store-a/catalogue", **self._auth())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["products"][0]["sku_code"], "SKU-1")
        self.assertEqual(response.json()["currency"], "INR")
