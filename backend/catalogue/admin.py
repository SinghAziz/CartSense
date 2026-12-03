"""Django admin for the catalogue.

The store dashboard is the manager's surface; this stays as a superuser fallback.
"""

from django.contrib import admin

from catalogue.models import (
    PriceRecord,
    Product,
    ProductBarcode,
    ProductDetectorClass,
    Store,
)


class ProductBarcodeInline(admin.TabularInline):
    model = ProductBarcode
    extra = 1


class ProductDetectorClassInline(admin.TabularInline):
    model = ProductDetectorClass
    extra = 1


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "location", "currency")
    search_fields = ("name", "slug")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("sku_code", "name", "store", "price_paise", "tax_rate", "active")
    list_filter = ("store", "active", "category")
    search_fields = ("sku_code", "name", "barcodes__barcode")
    inlines = (ProductBarcodeInline, ProductDetectorClassInline)


@admin.register(PriceRecord)
class PriceRecordAdmin(admin.ModelAdmin):
    list_display = ("product", "price_paise", "valid_from")
    list_filter = ("product__store",)
    readonly_fields = ("product", "price_paise", "valid_from")

    def has_add_permission(self, request):
        return False
