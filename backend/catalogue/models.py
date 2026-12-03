"""Store-owned catalogue. Products belong to one store; the same item in two stores is two rows."""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from ml.pricing.catalog import norm_barcode


class Store(models.Model):
    name = models.CharField(max_length=120)
    slug = models.SlugField(unique=True)
    location = models.CharField(max_length=200, blank=True)
    currency = models.CharField(max_length=3, default="INR")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Product(models.Model):
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="products")
    sku_code = models.CharField(max_length=64)
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=80, blank=True)
    price_paise = models.BigIntegerField(validators=[MinValueValidator(0)])
    tax_rate = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("0")
    )  # percent, e.g. 5.00
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sku_code"]
        constraints = [
            models.UniqueConstraint(
                fields=["store", "sku_code"], name="unique_sku_per_store"
            ),
            models.CheckConstraint(
                condition=Q(price_paise__gte=0), name="price_not_negative"
            ),
            models.CheckConstraint(
                condition=Q(tax_rate__gte=0) & Q(tax_rate__lte=100),
                name="tax_rate_is_a_percentage",
            ),
        ]

    def __str__(self):
        return f"{self.sku_code} {self.name}"

    def save(self, *args, **kwargs):
        """Append a PriceRecord whenever the price actually changes."""
        previous = None
        if self.pk:
            previous = (
                Product.objects.filter(pk=self.pk)
                .values_list("price_paise", flat=True)
                .first()
            )
        super().save(*args, **kwargs)
        if previous != self.price_paise:
            PriceRecord.objects.create(product=self, price_paise=self.price_paise)

    @property
    def price_rupees(self):
        return Decimal(self.price_paise) / 100


class ProductBarcode(models.Model):
    """One scannable code for a product. `store` is derived so uniqueness is a DB rule."""

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="barcodes"
    )
    store = models.ForeignKey(Store, on_delete=models.CASCADE, editable=False)
    barcode = models.CharField(max_length=32)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["store", "barcode"], name="unique_barcode_per_store"
            )
        ]

    def save(self, *args, **kwargs):
        self.store_id = self.product.store_id
        self.barcode = norm_barcode(self.barcode)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.barcode


class ProductDetectorClass(models.Model):
    """A detector label (e.g. `bottle`) that may indicate this product."""

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="detector_classes"
    )
    label = models.CharField(max_length=80)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["product", "label"], name="unique_label_per_product"
            )
        ]

    def __str__(self):
        return self.label


class PriceRecord(models.Model):
    """Price of a product from a moment onward, so past bills stay explainable."""

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="price_history"
    )
    price_paise = models.BigIntegerField(validators=[MinValueValidator(0)])
    valid_from = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-valid_from", "-id"]

    def __str__(self):
        return f"{self.product.sku_code} @ {self.price_paise} from {self.valid_from:%Y-%m-%d}"
