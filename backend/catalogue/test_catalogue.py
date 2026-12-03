"""The catalogue is data, not code: adding a SKU must never need a deploy."""

from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase

from catalogue.models import Product, ProductBarcode, Store
from catalogue.services import import_products


class StoreIsolationTests(TestCase):
    def setUp(self):
        self.store_a = Store.objects.create(name="Store A", slug="a")
        self.store_b = Store.objects.create(name="Store B", slug="b")
        self.water_a = Product.objects.create(
            store=self.store_a, sku_code="SKU-1", name="Water", price_paise=2000
        )
        self.water_b = Product.objects.create(
            store=self.store_b, sku_code="SKU-1", name="Water", price_paise=2500
        )

    def test_same_sku_in_two_stores_is_two_independent_rows(self):
        self.assertEqual(Product.objects.filter(store=self.store_a).count(), 1)
        self.assertEqual(Product.objects.filter(store=self.store_b).count(), 1)
        self.water_a.name = "Water (own brand)"
        self.water_a.save()
        self.water_b.refresh_from_db()
        self.assertEqual(self.water_b.name, "Water")

    def test_barcode_repeats_across_stores_but_not_within_one(self):
        ProductBarcode.objects.create(product=self.water_a, barcode="5900000000015")
        ProductBarcode.objects.create(product=self.water_b, barcode="5900000000015")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ProductBarcode.objects.create(
                    product=self.water_a, barcode="5900000000015"
                )

    def test_barcode_is_normalised_so_ean13_and_upca_are_one_code(self):
        ProductBarcode.objects.create(product=self.water_a, barcode="0590000000015")
        self.assertEqual(self.water_a.barcodes.get().barcode, "590000000015")


class PriceHistoryTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="S", slug="s")
        self.product = Product.objects.create(
            store=self.store, sku_code="SKU-1", name="Water", price_paise=2000
        )

    def test_creation_records_the_first_price(self):
        self.assertEqual(self.product.price_history.count(), 1)
        self.assertEqual(self.product.price_history.get().price_paise, 2000)

    def test_changing_the_price_appends_a_record(self):
        self.product.price_paise = 2500
        self.product.save()

        self.assertEqual(
            [r.price_paise for r in self.product.price_history.all()], [2500, 2000]
        )

    def test_saving_without_a_price_change_does_not_append(self):
        self.product.name = "Water 1L"
        self.product.save()

        self.assertEqual(self.product.price_history.count(), 1)

    def test_price_cannot_be_negative(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Product.objects.create(
                    store=self.store, sku_code="SKU-2", name="X", price_paise=-1
                )


class ImportTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(name="S", slug="s")

    def test_import_creates_products_barcodes_and_classes(self):
        result = import_products(
            self.store,
            "sku_code,name,price,barcode,detector_classes\n"
            "SKU-9,Cola,40.00,1111111111116,bottle|cup\n",
        )

        self.assertEqual((result.created, result.updated), (1, 0))
        self.assertEqual(result.errors, [])
        product = Product.objects.get(sku_code="SKU-9")
        self.assertEqual(product.price_paise, 4000)
        self.assertEqual(product.barcodes.get().barcode, "1111111111116")
        self.assertEqual(
            sorted(product.detector_classes.values_list("label", flat=True)),
            ["bottle", "cup"],
        )

    def test_bad_rows_are_reported_and_good_rows_still_import(self):
        result = import_products(
            self.store,
            "sku_code,name,price\n"
            "SKU-1,Fine,10.00\n"
            "SKU-2,TooPrecise,10.001\n"
            "SKU-3,Negative,-5\n",
        )

        self.assertEqual(result.created, 1)
        self.assertEqual(len(result.errors), 2)
        self.assertTrue(result.errors[0].startswith("line 3"))
        self.assertEqual(Product.objects.count(), 1)

    def test_reimporting_updates_instead_of_duplicating(self):
        text = "sku_code,name,price\nSKU-1,Water,10.00\n"
        import_products(self.store, text)
        text = "sku_code,name,price\nSKU-1,Water 1L,12.00\n"
        result = import_products(self.store, text)

        self.assertEqual((result.created, result.updated), (0, 1))
        product = Product.objects.get(sku_code="SKU-1")
        self.assertEqual(product.name, "Water 1L")
        self.assertEqual(product.price_paise, 1200)
        self.assertEqual(product.price_history.count(), 2)

    def test_missing_required_column_is_a_clear_error(self):
        with self.assertRaises(ValueError):
            import_products(self.store, "sku_code,name\nSKU-1,Water\n")


class ImportEndpointTests(TestCase):
    """The upload is untrusted input crossing a trust boundary."""

    def setUp(self):
        self.store = Store.objects.create(name="S", slug="s")

    def _manager(self):
        from django.contrib.auth import get_user_model

        from dashboard.models import StoreRole

        user = get_user_model().objects.create_user("manager", password="x")
        StoreRole.objects.create(
            user=user, store=self.store, role=StoreRole.Role.STORE_MANAGER
        )
        self.client.login(username="manager", password="x")

    def test_requires_authentication(self):
        response = self.client.post("/api/staff/products/import", {"store": "s"})

        self.assertIn(response.status_code, (401, 403))

    def test_authenticated_import_reports_counts(self):
        self._manager()

        response = self.client.post(
            "/api/staff/products/import",
            {
                "store": "s",
                "file": SimpleUploadedFile(
                    "catalogue.csv",
                    b"sku_code,name,price\nSKU-1,Water,10.00\n",
                    content_type="text/csv",
                ),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["created"], 1)

    def test_unknown_store_is_rejected(self):
        self._manager()

        response = self.client.post(
            "/api/staff/products/import",
            {
                "store": "nope",
                "file": SimpleUploadedFile(
                    "c.csv", b"sku_code,name,price\n", "text/csv"
                ),
            },
        )

        self.assertEqual(response.status_code, 400)


class SeedCommandTests(TestCase):
    def test_seed_is_idempotent_and_priced_in_inr(self):
        call_command("seed_catalogue", verbosity=0)
        call_command("seed_catalogue", verbosity=0)

        self.assertEqual(Store.objects.count(), 1)
        self.assertEqual(Product.objects.count(), 6)
        water = Product.objects.get(sku_code="SKU-1001")
        self.assertIsInstance(water.price_rupees, Decimal)
        self.assertEqual(water.price_rupees, Decimal("20.00"))
        self.assertEqual(water.price_history.count(), 1)
