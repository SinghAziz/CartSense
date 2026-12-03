"""Seed a two-store demo with real barcodes and staff accounts.

Run on an empty database: `manage.py seed_demo`. Running it again updates the
same rows instead of duplicating them.
"""

from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from catalogue.barcodes import ean13, ean13_svg
from catalogue.models import (
    Product,
    ProductBarcode,
    ProductDetectorClass,
    Store,
)
from dashboard.models import StoreRole

DEMO_PASSWORD = "cartsense"
OUTPUT = Path(settings.BASE_DIR).parent / "outputs" / "demo_barcodes.html"

# sku, name, price (paise), tax %, COCO class, 12-digit barcode body
STORE_A = ("Demo Store — MG Road", "demo-store")
STORE_B = ("Demo Store — Indiranagar", "demo-store-north")

PRODUCTS = {
    STORE_A[1]: [
        ("SKU-1001", "Mineral Water 500ml", 2000, 5, "bottle", "890123400001"),
        ("SKU-1002", "Sparkling Water 1L", 3500, 5, "bottle", "890123400002"),
        ("SKU-2001", "Banana (each)", 1000, 0, "banana", "890123400003"),
        ("SKU-2002", "Apple (each)", 3000, 0, "apple", "890123400004"),
        ("SKU-2003", "Orange (each)", 2000, 0, "orange", "890123400005"),
        ("SKU-3001", "Ceramic Mug", 19900, 18, "cup", "890123400006"),
        ("SKU-4001", "Notebook A5", 6000, 5, "book", "890123400007"),
    ],
    STORE_B[1]: [
        ("SKU-1001", "Cola 750ml", 4000, 5, "bottle", "890123400011"),
        ("SKU-1002", "Orange Juice 1L", 5500, 5, "bottle", "890123400012"),
        ("SKU-2001", "Banana (each)", 1200, 0, "banana", "890123400013"),
        ("SKU-2002", "Apple (each)", 2500, 0, "apple", "890123400014"),
        ("SKU-3001", "Paper Cups (pack)", 4500, 18, "cup", "890123400015"),
        ("SKU-4001", "Notebook A6", 7500, 5, "book", "890123400016"),
    ],
}

ACCOUNTS = [
    ("admin", None, StoreRole.Role.PLATFORM_ADMIN),
    ("manager-a", STORE_A[1], StoreRole.Role.STORE_MANAGER),
    ("manager-b", STORE_B[1], StoreRole.Role.STORE_MANAGER),
    ("staff-a", STORE_A[1], StoreRole.Role.STAFF),
]


class Command(BaseCommand):
    help = "Seed two demo stores, products with printable barcodes, and staff accounts."

    def add_arguments(self, parser):
        parser.add_argument("--password", default=DEMO_PASSWORD)
        parser.add_argument(
            "--output",
            default=str(OUTPUT),
            help="Where to write the printable barcode sheet.",
        )
        parser.add_argument(
            "--no-barcodes", action="store_true", help="Skip the printable sheet."
        )

    def handle(self, *args, **options):
        stores = {}
        for name, slug in (STORE_A, STORE_B):
            store, _ = Store.objects.update_or_create(
                slug=slug,
                defaults={
                    "name": name,
                    "currency": "INR",
                    "location": name.split("—")[1].strip(),
                },
            )
            stores[slug] = store

        User = get_user_model()
        for username, store_slug, role in ACCOUNTS:
            user = User.objects.filter(username=username).first()
            if user is None:
                user = User.objects.create_user(username, password=options["password"])
            if role == StoreRole.Role.PLATFORM_ADMIN:
                user.is_staff = True
                user.is_superuser = True
            user.save()
            store = stores[store_slug] if store_slug else None
            row = StoreRole.objects.filter(user=user, store=store).first()
            if row is None:
                StoreRole.objects.create(user=user, store=store, role=role)
            elif row.role != role:
                row.role = role
                row.save(update_fields=["role"])

        seeded = []
        for slug, products in PRODUCTS.items():
            store = stores[slug]
            for sku, name, price, tax, detector_class, body in products:
                barcode = ean13(body)
                product, _ = Product.objects.update_or_create(
                    store=store,
                    sku_code=sku,
                    defaults={
                        "name": name,
                        "price_paise": price,
                        "tax_rate": tax,
                        "active": True,
                    },
                )
                product.barcodes.exclude(barcode=barcode).delete()
                ProductBarcode.objects.get_or_create(product=product, barcode=barcode)
                product.detector_classes.exclude(label=detector_class).delete()
                ProductDetectorClass.objects.get_or_create(
                    product=product, label=detector_class
                )
                seeded.append((store, product, barcode))

        self.stdout.write(
            f"Seeded {len(stores)} stores, {len(seeded)} products, "
            f"{len(ACCOUNTS)} accounts (password: {options['password']})."
        )
        for username, _, role in ACCOUNTS:
            self.stdout.write(f"  {username:<10} {role}")

        if not options["no_barcodes"]:
            path = Path(options["output"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(self._sheet(seeded), encoding="utf-8")
            self.stdout.write(f"Barcode sheet: {path}")
            self.stdout.write(
                "Print it at 100% scale; each symbol has its quiet zones."
            )

    def _sheet(self, seeded):
        rows = []
        current = None
        for store, product, barcode in seeded:
            if store.slug != current:
                if current is not None:
                    rows.append("</section>")
                current = store.slug
                rows.append(
                    f"<section><h2>{store.name}</h2>"
                    f'<p class="hint">{store.slug} · print at 100%</p>'
                )
            rows.append(
                f"<article><h3>{product.name}</h3>"
                f"<p>{product.sku_code} · INR {product.price_paise / 100:.2f}</p>"
                f"{ean13_svg(barcode)}</article>"
            )
        if current is not None:
            rows.append("</section>")
        return (
            "<!doctype html><html><head><meta charset='utf-8'>"
            "<title>CartSense demo barcodes</title><style>"
            "body{font-family:system-ui,sans-serif;margin:2rem;color:#111}"
            "section{margin-bottom:2rem;break-inside:avoid}"
            ".hint{color:#666;font-size:.85rem}"
            "article{display:inline-block;vertical-align:top;width:12rem;"
            "margin:0 .75rem .75rem 0;padding:.5rem;border:1px solid #ddd;"
            "break-inside:avoid}"
            "h3{font-size:.95rem;margin:.2rem 0}h2{margin-bottom:.2rem}"
            "p{font-size:.8rem;margin:.2rem 0}"
            "svg{max-width:100%;height:auto}"
            "@media print{article{border-color:#999}}"
            "</style></head><body><h1>CartSense demo barcodes</h1>"
            + "".join(rows)
            + "</body></html>"
        )
