"""Catalogue writes: add a SKU without a deploy, keep price history, never break a bill."""

from django.contrib.auth import get_user_model
from django.test import TestCase

from carts.perception import catalog_for
from catalogue.models import Product, ProductBarcode, Store
from dashboard.models import StoreRole

User = get_user_model()


class CatalogueWriteTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="Store A", slug="store-a")
        self.other = Store.objects.create(name="Store B", slug="store-b")
        self.manager = User.objects.create_user("manager", password="x")
        StoreRole.objects.create(
            user=self.manager, store=self.store, role=StoreRole.Role.STORE_MANAGER
        )
        self.staff = User.objects.create_user("staff", password="x")
        StoreRole.objects.create(
            user=self.staff, store=self.store, role=StoreRole.Role.STAFF
        )
        self.client.force_login(self.manager)

    def _create(self, **overrides):
        body = {
            "store": self.store.slug,
            "sku_code": "SKU-9001",
            "name": "Coconut Water",
            "category": "drinks",
            "price_paise": 4500,
            "tax_rate": "5",
            "barcodes": ["8901234567890"],
            "detector_classes": ["bottle"],
        }
        body.update(overrides)
        return self.client.post(
            "/api/staff/products", body, content_type="application/json"
        )

    def test_a_manager_adds_a_sku_and_the_next_identifier_sees_it(self):
        response = self._create()

        self.assertEqual(response.status_code, 201)
        product = Product.objects.get(sku_code="SKU-9001")
        self.assertEqual(product.price_paise, 4500)
        self.assertEqual(product.barcodes.get().barcode, "8901234567890")
        self.assertIn("SKU-9001", catalog_for(self.store).products)

    def test_a_duplicate_sku_is_a_field_error(self):
        self._create()

        response = self._create(name="Duplicate")

        self.assertEqual(response.status_code, 400)
        self.assertIn("sku_code", response.json()["fields"])
        self.assertEqual(Product.objects.count(), 1)

    def test_a_barcode_already_used_in_the_store_is_a_field_error(self):
        self._create()

        response = self._create(sku_code="SKU-9002")

        self.assertEqual(response.status_code, 400)
        self.assertIn("barcodes", response.json()["fields"])
        self.assertIn("SKU-9001", response.json()["fields"]["barcodes"])
        self.assertFalse(Product.objects.filter(sku_code="SKU-9002").exists())

    def test_the_same_barcode_may_exist_in_another_store(self):
        ProductBarcode.objects.create(
            product=Product.objects.create(
                store=self.other, sku_code="SKU-B", name="B", price_paise=100
            ),
            barcode="8901234567890",
        )

        response = self._create()

        self.assertEqual(response.status_code, 201)

    def test_a_price_edit_appends_to_history(self):
        self._create()
        product = Product.objects.get(sku_code="SKU-9001")
        product.price_paise = 4500
        product.save()

        response = self.client.patch(
            f"/api/staff/products/{product.id}",
            {
                "sku_code": "SKU-9001",
                "name": "Coconut Water",
                "category": "drinks",
                "price_paise": 5200,
                "tax_rate": "5",
                "barcodes": ["8901234567890"],
                "detector_classes": ["bottle"],
                "active": True,
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["price_paise"], 5200)
        history = self.client.get(f"/api/staff/products/{product.id}/prices").json()[
            "prices"
        ]
        self.assertEqual([row["price_paise"] for row in history], [5200, 4500])

    def test_deactivating_removes_it_from_identification_but_keeps_history(self):
        self._create()
        product = Product.objects.get(sku_code="SKU-9001")

        response = self.client.patch(
            f"/api/staff/products/{product.id}",
            {
                "sku_code": product.sku_code,
                "name": product.name,
                "price_paise": product.price_paise,
                "tax_rate": "5",
                "barcodes": ["8901234567890"],
                "detector_classes": ["bottle"],
                "active": False,
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("SKU-9001", catalog_for(self.store).products)
        self.assertTrue(Product.objects.filter(pk=product.pk).exists())
        self.assertEqual(product.price_history.count(), 1)

    def test_a_plain_staff_role_cannot_write(self):
        self.client.force_login(self.staff)

        self.assertEqual(self._create().status_code, 403)
        self.assertFalse(Product.objects.filter(sku_code="SKU-9001").exists())

    def test_a_manager_cannot_edit_another_stores_product(self):
        foreign = Product.objects.create(
            store=self.other, sku_code="SKU-B", name="B", price_paise=100
        )

        response = self.client.patch(
            f"/api/staff/products/{foreign.id}",
            {"sku_code": "SKU-B", "price_paise": 200},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 404)
        foreign.refresh_from_db()
        self.assertEqual(foreign.price_paise, 100)

    def test_partial_update_does_not_wipe_barcodes(self):
        self._create()
        product = Product.objects.get(sku_code="SKU-9001")

        response = self.client.patch(
            f"/api/staff/products/{product.id}",
            {"active": False},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        product.refresh_from_db()
        self.assertFalse(product.active)
        self.assertEqual(product.barcodes.count(), 1)
        self.assertEqual(product.detector_classes.count(), 1)
