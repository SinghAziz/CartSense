"""Selective OCR adapters. OCR text is evidence only; it never independently commits a SKU."""

from dataclasses import dataclass
import re
import unicodedata


@dataclass
class OCRResult:
    text: str
    confidence: float | None
    status: str  # READ | UNREADABLE | UNAVAILABLE | ERROR


def normalize_text(value):
    value = (
        unicodedata.normalize("NFKD", value or "")
        .encode("ascii", "ignore")
        .decode()
        .lower()
    )
    return " ".join(re.findall(r"[a-z0-9]+", value))


def catalogue_text_candidates(text, catalog):
    """Return normalized name/category matches for review; no score is called probability."""
    needle = normalize_text(text)
    if not needle:
        return []
    found = []
    for product in catalog.products.values():
        haystack = normalize_text(f"{product.name} {product.category}")
        tokens = set(needle.split())
        overlap = len(tokens & set(haystack.split()))
        if overlap:
            found.append({"sku_id": product.sku_id, "token_overlap": overlap})
    return sorted(found, key=lambda x: x["token_overlap"], reverse=True)
