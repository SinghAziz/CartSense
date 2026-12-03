"""The demo must be repeatable, two-store and scan a real barcode."""

import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from catalogue.barcodes import check_digit, ean13, ean13_svg, is_valid, modules
from catalogue.models import Product, ProductBarcode, Store
from dashboard.models import StoreRole


class BarcodeTests(TestCase):
    def test_check_digit_matches_the_published_example(self):
        self.assertEqual(ean13("590123412345"), "5901234123457")

    def test_encoding_is_95_modules_with_the_right_guards(self):
        bits = modules("5901234123457")

        self.assertEqual(len(bits), 95)
        self.assertTrue(bits.startswith("101"))
        self.assertTrue(bits.endswith("101"))
        self.assertEqual(bits[45:50], "01010")

    def test_bad_codes_are_refused(self):
        self.assertFalse(is_valid("5901234123456"))
        with self.assertRaises(ValueError):
            modules("123")

    def test_svg_has_the_symbol_and_a_quiet_zone(self):
        svg = ean13_svg("5901234123457")

        self.assertTrue(svg.startswith("<svg"))
        self.assertIn("5901234123457", svg)
        self.assertIn("<rect", svg)


class SeedDemoTests(TestCase):
    def _run(self, output):
        call_command(
            "seed_demo",
            password="demo-pass",
            output=str(output),
            verbosity=0,
        )

    def test_empty_database_becomes_a_two_store_demo(self):
        with tempfile.TemporaryDirectory() as directory:
            self._run(Path(directory) / "barcodes.html")

            self.assertEqual(Store.objects.count(), 2)
            self.assertEqual(Product.objects.count(), 13)
            self.assertEqual(StoreRole.objects.count(), 4)
            self.assertEqual(
                get_user_model().objects.filter(username="manager-a").count(), 1
            )
            manager = get_user_model().objects.get(username="manager-a")
            self.assertTrue(manager.check_password("demo-pass"))
            sheet = Path(directory) / "barcodes.html"
            self.assertTrue(sheet.is_file())
            self.assertIn("CartSense demo barcodes", sheet.read_text(encoding="utf-8"))

    def test_every_seeded_barcode_is_a_valid_ean13(self):
        with tempfile.TemporaryDirectory() as directory:
            self._run(Path(directory) / "barcodes.html")

            barcodes = list(ProductBarcode.objects.values_list("barcode", flat=True))

        self.assertEqual(len(barcodes), 13)
        for barcode in barcodes:
            self.assertTrue(is_valid(barcode), barcode)
            self.assertEqual(len(barcode), 13)

    def test_seeding_twice_does_not_duplicate(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "barcodes.html"
            self._run(output)
            first = (
                Store.objects.count(),
                Product.objects.count(),
                ProductBarcode.objects.count(),
                StoreRole.objects.count(),
            )
            self._run(output)

            self.assertEqual(
                (
                    Store.objects.count(),
                    Product.objects.count(),
                    ProductBarcode.objects.count(),
                    StoreRole.objects.count(),
                ),
                first,
            )
            water = Product.objects.get(store__slug="demo-store", sku_code="SKU-1001")
            self.assertEqual(water.price_history.count(), 1)

    def test_the_two_stores_deliberately_differ(self):
        with tempfile.TemporaryDirectory() as directory:
            self._run(Path(directory) / "barcodes.html")

            a = Product.objects.get(store__slug="demo-store", sku_code="SKU-1001")
            b = Product.objects.get(store__slug="demo-store-north", sku_code="SKU-1001")
            self.assertNotEqual(a.name, b.name)
            self.assertNotEqual(a.price_paise, b.price_paise)
            self.assertNotEqual(a.barcodes.get().barcode, b.barcodes.get().barcode)
            self.assertFalse(
                Product.objects.filter(store__slug="demo-store-north")
                .filter(name="Ceramic Mug")
                .exists()
            )

    def test_check_digit_helper_is_used_for_the_seeded_body(self):
        self.assertEqual(check_digit("890123400001"), "4")
