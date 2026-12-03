"""The one security boundary: a staff role sees its own stores and nothing else."""

import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase

from carts.models import Device, ShoppingSession
from carts.models import Exception as ReviewException
from carts.services import CartService
from catalogue.models import Product, Store
from dashboard.models import StoreRole
from ml.common import Event

User = get_user_model()


def staff_user(username, role, store=None):
    user = User.objects.create_user(username, password="x")
    StoreRole.objects.create(user=user, role=role, store=store)
    return user


def unresolved(session):
    return CartService(session).submit(
        Event(
            event_id="E-" + uuid.uuid4().hex[:8],
            session_id=session.session_id,
            timestamp="2026-12-03T12:00:00+00:00",
            media_time_s=0.0,
            event_type="ADD",
            state="NEEDS_REVIEW",
            sku_id=None,
            track_id=1,
            verification="UNRESOLVED",
            detector_confidence=0.5,
            evidence="one bottle",
            dedupe_key=uuid.uuid4().hex,
        )
    )


class ScopingTests(TestCase):
    def setUp(self):
        self.a = Store.objects.create(name="Store A", slug="store-a")
        self.b = Store.objects.create(name="Store B", slug="store-b")
        self.product_a = Product.objects.create(
            store=self.a, sku_code="SKU-A", name="A", price_paise=100
        )
        self.product_b = Product.objects.create(
            store=self.b, sku_code="SKU-B", name="B", price_paise=200
        )
        device, _ = Device.register()
        self.session_a = ShoppingSession.start(store=self.a, device=device)
        self.session_b = ShoppingSession.start(store=self.b, device=device)
        unresolved(self.session_a)
        unresolved(self.session_b)
        self.exception_a = ReviewException.objects.get(event__session=self.session_a)
        self.exception_b = ReviewException.objects.get(event__session=self.session_b)
        self.manager_a = staff_user("manager-a", StoreRole.Role.STORE_MANAGER, self.a)
        self.staff_a = staff_user("staff-a", StoreRole.Role.STAFF, self.a)
        self.admin = staff_user("admin", StoreRole.Role.PLATFORM_ADMIN)

    def login(self, user):
        self.client.force_login(user)

    # ------------------------------------------------------------ isolation

    def test_a_manager_only_sees_its_own_store_everywhere(self):
        self.login(self.manager_a)

        sessions = self.client.get("/api/staff/sessions").json()["sessions"]
        products = self.client.get("/api/staff/products").json()["products"]
        exceptions = self.client.get("/api/staff/exceptions").json()["exceptions"]
        export = self.client.get("/api/staff/reports/sessions.csv").content.decode()

        self.assertEqual(
            [s["session_id"] for s in sessions], [self.session_a.session_id]
        )
        self.assertEqual([p["store"] for p in products], ["store-a"])
        self.assertEqual([e["id"] for e in exceptions], [self.exception_a.id])
        self.assertIn(self.session_a.session_id, export)
        self.assertNotIn(self.session_b.session_id, export)
        self.assertNotIn("store-b", export)

    def test_another_stores_session_is_a_404_not_a_redirect(self):
        self.login(self.manager_a)

        response = self.client.get(f"/api/staff/sessions/{self.session_b.session_id}")

        self.assertEqual(response.status_code, 404)

    def test_another_stores_exception_and_crop_are_404(self):
        self.login(self.manager_a)

        resolve = self.client.post(
            f"/api/staff/exceptions/{self.exception_b.id}/resolve",
            {"action": "reject", "reason": "no"},
            content_type="application/json",
        )
        crop = self.client.get(f"/api/staff/exceptions/{self.exception_b.id}/crop.jpg")

        self.assertEqual(resolve.status_code, 404)
        self.assertEqual(crop.status_code, 404)
        self.assertEqual(
            ReviewException.objects.get(pk=self.exception_b.id).status,
            ReviewException.Status.OPEN,
        )

    def test_platform_admin_sees_every_store_and_can_switch(self):
        self.login(self.admin)

        everything = self.client.get("/api/staff/sessions").json()["sessions"]
        only_b = self.client.get("/api/staff/sessions?store=store-b").json()["sessions"]
        stores = self.client.get("/api/staff/stores").json()["stores"]

        self.assertEqual(len(everything), 2)
        self.assertEqual([s["store"] for s in only_b], ["store-b"])
        self.assertEqual({s["slug"] for s in stores}, {"store-a", "store-b"})

    # ------------------------------------------------------------- roles

    def test_plain_staff_may_resolve_but_not_edit_the_catalogue(self):
        self.login(self.staff_a)

        resolved = self.client.post(
            f"/api/staff/exceptions/{self.exception_a.id}/resolve",
            {"action": "reject", "reason": "false positive"},
            content_type="application/json",
        )
        from django.core.files.uploadedfile import SimpleUploadedFile

        upload = SimpleUploadedFile(
            "products.csv",
            b"sku_code,name,price\nSKU-X,Thing,10\n",
            content_type="text/csv",
        )
        imported = self.client.post(
            "/api/staff/products/import", {"store": "store-a", "file": upload}
        )

        self.assertEqual(resolved.status_code, 200)
        self.assertEqual(imported.status_code, 403)

    def test_a_store_manager_may_import_into_its_own_store_only(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.login(self.manager_a)
        upload = SimpleUploadedFile(
            "products.csv",
            b"sku_code,name,price\nSKU-X,Thing,10\n",
            content_type="text/csv",
        )

        own = self.client.post(
            "/api/staff/products/import", {"store": "store-a", "file": upload}
        )
        other = self.client.post(
            "/api/staff/products/import", {"store": "store-b", "file": upload}
        )

        self.assertEqual(own.status_code, 200)
        self.assertEqual(other.status_code, 400)
        self.assertTrue(Product.objects.filter(store=self.a, sku_code="SKU-X").exists())
        self.assertFalse(
            Product.objects.filter(store=self.b, sku_code="SKU-X").exists()
        )

    # ------------------------------------------------------------- auth

    def test_every_staff_endpoint_refuses_an_anonymous_caller(self):
        for path in (
            "/api/staff/overview",
            "/api/staff/stores",
            "/api/staff/products",
            "/api/staff/sessions",
            "/api/staff/exceptions",
            "/api/staff/reports/sessions.csv",
        ):
            self.assertIn(self.client.get(path).status_code, (401, 403), path)

    def test_anonymous_staff_calls_get_403(self):
        self.assertEqual(self.client.get("/api/staff/sessions").status_code, 403)

    def test_a_device_token_cannot_use_staff_endpoints(self):
        _, token = Device.register()

        response = self.client.get("/api/staff/sessions", HTTP_X_DEVICE_TOKEN=token)

        self.assertEqual(response.status_code, 403)

    def test_login_requires_a_staff_role(self):
        User.objects.create_user("outsider", password="x")

        rejected = self.client.post(
            "/api/auth/login",
            {"username": "outsider", "password": "x"},
            content_type="application/json",
        )
        wrong = self.client.post(
            "/api/auth/login",
            {"username": "manager-a", "password": "nope"},
            content_type="application/json",
        )

        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(wrong.status_code, 400)

    def test_login_logout_round_trip(self):
        login = self.client.post(
            "/api/auth/login",
            {"username": "manager-a", "password": "x"},
            content_type="application/json",
        )
        self.assertEqual(login.status_code, 200)
        self.assertTrue(login.json()["authenticated"])
        self.assertEqual(login.json()["roles"][0]["role"], "store_manager")
        self.assertEqual(self.client.get("/api/staff/sessions").status_code, 200)

        logout = self.client.post("/api/auth/logout")
        self.assertEqual(logout.status_code, 200)
        self.assertIn(self.client.get("/api/staff/sessions").status_code, (401, 403))

    def test_session_endpoint_answers_who_am_i(self):
        self.assertEqual(
            self.client.get("/api/auth/session").json(), {"authenticated": False}
        )
        self.login(self.admin)
        body = self.client.get("/api/auth/session").json()
        self.assertTrue(body["authenticated"])
        self.assertTrue(body["is_platform_admin"])
