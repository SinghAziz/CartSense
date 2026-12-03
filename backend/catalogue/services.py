"""CSV catalogue import. A store manager pastes a file; bad rows are reported, not fatal."""

import csv
import io
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from catalogue.models import Product, ProductBarcode, ProductDetectorClass

REQUIRED_COLUMNS = ("sku_code", "name", "price")
OPTIONAL_COLUMNS = ("category", "tax_rate", "barcode", "detector_classes")
CLASS_SEPARATOR = "|"


@dataclass
class ImportResult:
    created: int = 0
    updated: int = 0
    errors: list = field(default_factory=list)


def _to_paise(raw):
    """'120.50' -> 12050. Reject anything that is not a whole number of paise."""
    value = Decimal(str(raw).strip().replace(",", ""))
    if value < 0:
        raise ValueError("price cannot be negative")
    paise = value * 100
    if paise != paise.to_integral_value():
        raise ValueError("price has more than two decimal places")
    return int(paise)


def import_products(store, source):
    """Import products for one store from a CSV file object or string.

    Rows are matched on SKU: an existing SKU updates, a new one creates.
    Every barcode and detector class in the row is added if absent.
    """
    text = source.read() if hasattr(source, "read") else source
    if isinstance(text, bytes):
        text = text.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"missing columns: {', '.join(missing)}")

    result = ImportResult()
    for line_number, row in enumerate(reader, start=2):
        sku_code = (row.get("sku_code") or "").strip()
        if not sku_code:
            continue
        try:
            price_paise = _to_paise(row["price"])
            tax_rate = Decimal((row.get("tax_rate") or "0").strip() or "0")
            if not Decimal("0") <= tax_rate <= Decimal("100"):
                raise ValueError("tax_rate must be between 0 and 100")
        except (InvalidOperation, ValueError) as exc:
            result.errors.append(f"line {line_number}: {row.get('sku_code')}: {exc}")
            continue

        product, created = Product.objects.update_or_create(
            store=store,
            sku_code=sku_code,
            defaults={
                "name": (row.get("name") or "").strip() or sku_code,
                "category": (row.get("category") or "").strip(),
                "price_paise": price_paise,
                "tax_rate": tax_rate,
            },
        )
        if created:
            result.created += 1
        else:
            result.updated += 1

        barcode = (row.get("barcode") or "").strip()
        if barcode:
            try:
                ProductBarcode.objects.get_or_create(product=product, barcode=barcode)
            except Exception as exc:  # unique (store, barcode) collision
                result.errors.append(
                    f"line {line_number}: barcode {barcode} is already used in "
                    f"this store ({exc.__class__.__name__})"
                )

        for label in (row.get("detector_classes") or "").split(CLASS_SEPARATOR):
            label = label.strip()
            if label:
                ProductDetectorClass.objects.get_or_create(product=product, label=label)

    return result
