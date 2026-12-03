"""Seed one demo store with the sample catalogue, priced in INR."""

import json
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from catalogue.models import (
    Product,
    ProductBarcode,
    ProductDetectorClass,
    Store,
)

# The sample catalogue was written in mock USD; these are deliberate demo prices in INR.
DEMO_PRICES_INR = {
    "SKU-1001": "20.00",
    "SKU-1002": "35.00",
    "SKU-2001": "10.00",
    "SKU-2002": "30.00",
    "SKU-2003": "20.00",
    "SKU-3001": "199.00",
}


class Command(BaseCommand):
    help = "Create the demo store and its catalogue. Safe to run more than once."

    def handle(self, *args, **options):
        store, _ = Store.objects.get_or_create(
            slug="demo-store",
            defaults={"name": "Demo Store", "location": "Ludhiana"},
        )
        catalogue_path = Path(settings.REPO_ROOT) / "data" / "catalog.json"
        sample = json.loads(catalogue_path.read_text(encoding="utf-8"))

        for entry in sample["products"]:
            sku = entry["sku_id"]
            rupees = Decimal(DEMO_PRICES_INR.get(sku, "0.00"))
            product, _ = Product.objects.update_or_create(
                store=store,
                sku_code=sku,
                defaults={
                    "name": entry["name"].replace("Mock ", ""),
                    "category": entry.get("category", ""),
                    "price_paise": int(rupees * 100),
                },
            )
            for barcode in entry.get("barcodes", []):
                ProductBarcode.objects.get_or_create(product=product, barcode=barcode)
            for label in entry.get("detector_classes", []):
                ProductDetectorClass.objects.get_or_create(product=product, label=label)
            self.stdout.write(f"  {sku}  INR {rupees}  {product.name}")

        self.stdout.write(self.style.SUCCESS(f"Seeded {store.name}: {store.slug}"))
