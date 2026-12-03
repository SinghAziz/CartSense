"""Catalogue HTTP endpoints, scoped to the caller's store and role."""

from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from catalogue.models import (
    Product,
    ProductBarcode,
    ProductDetectorClass,
    Store,
)
from catalogue.services import import_products
from dashboard.permissions import (
    IsStaff,
    can_manage_store,
    stores_for,
)
from ml.pricing.catalog import norm_barcode


def _store_for_write(request, slug):
    store = Store.objects.filter(slug=slug).first()
    if store is None or store not in stores_for(request.user):
        return None, Response(
            {"detail": "unknown store"}, status=status.HTTP_400_BAD_REQUEST
        )
    if not can_manage_store(request.user, store):
        return None, Response(
            {"detail": "your role cannot edit the catalogue"},
            status=status.HTTP_403_FORBIDDEN,
        )
    return store, None


def _product_payload(product, user):
    return {
        "id": product.id,
        "store": product.store.slug,
        "sku_code": product.sku_code,
        "name": product.name,
        "category": product.category,
        "price_paise": product.price_paise,
        "tax_rate": str(product.tax_rate),
        "active": product.active,
        "barcodes": [barcode.barcode for barcode in product.barcodes.all()],
        "detector_classes": [
            detector_class.label for detector_class in product.detector_classes.all()
        ],
        "can_manage": can_manage_store(user, product.store),
    }


def _read_product_input(request, store, product=None):
    """Validate the form before writing anything. Omitted fields keep their value."""
    data = request.data
    errors = {}

    def current(field, fallback=None):
        return getattr(product, field) if product is not None else fallback

    sku_code = str(data.get("sku_code", current("sku_code", ""))).strip()
    if not sku_code:
        errors["sku_code"] = "required"
    elif (
        Product.objects.filter(store=store, sku_code=sku_code)
        .exclude(pk=product.pk if product else None)
        .exists()
    ):
        errors["sku_code"] = "already used in this store"

    name = str(data.get("name", current("name", ""))).strip() or sku_code

    if "price_paise" in data or product is None:
        try:
            price_paise = int(data.get("price_paise"))
            if price_paise < 0:
                raise ValueError
        except (TypeError, ValueError):
            price_paise = None
            errors["price_paise"] = "a whole number of paise is required"
    else:
        price_paise = product.price_paise

    if "tax_rate" in data or product is None:
        try:
            tax_rate = Decimal(str(data.get("tax_rate", "0") or "0"))
            if not Decimal("0") <= tax_rate <= Decimal("100"):
                raise InvalidOperation
        except InvalidOperation:
            tax_rate = None
            errors["tax_rate"] = "must be between 0 and 100"
    else:
        tax_rate = product.tax_rate

    if "barcodes" in data or product is None:
        barcodes = []
        for raw in data.get("barcodes") or []:
            barcode = norm_barcode(raw)
            if barcode and barcode not in barcodes:
                barcodes.append(barcode)
    else:
        barcodes = [barcode.barcode for barcode in product.barcodes.all()]

    clashes = (
        ProductBarcode.objects.filter(store=store, barcode__in=barcodes)
        .exclude(product=product)
        .select_related("product")
        if barcodes
        else []
    )
    clashes = list(clashes)
    if clashes:
        errors["barcodes"] = (
            f"already used in this store by {clashes[0].product.sku_code}"
        )

    if "detector_classes" in data or product is None:
        detector_classes = [
            str(label).strip()
            for label in (data.get("detector_classes") or [])
            if str(label).strip()
        ]
    else:
        detector_classes = [label.label for label in product.detector_classes.all()]

    return (
        {
            "sku_code": sku_code,
            "name": name,
            "category": str(data.get("category", current("category", ""))).strip(),
            "price_paise": price_paise,
            "tax_rate": tax_rate,
            "active": bool(data.get("active", current("active", True))),
            "barcodes": barcodes,
            "detector_classes": detector_classes,
        },
        errors,
    )


def _apply_barcodes(product, barcodes):
    product.barcodes.exclude(barcode__in=barcodes).delete()
    for barcode in barcodes:
        ProductBarcode.objects.get_or_create(product=product, barcode=barcode)


def _apply_detector_classes(product, labels):
    product.detector_classes.exclude(label__in=labels).delete()
    for label in labels:
        ProductDetectorClass.objects.get_or_create(product=product, label=label)


@api_view(["POST"])
@permission_classes([IsStaff])
@parser_classes([MultiPartParser, FormParser])
def import_catalogue(request):
    """Bulk-add products to one store from a CSV upload."""
    store, error = _store_for_write(request, request.data.get("store", ""))
    if error:
        return error
    upload = request.FILES.get("file")
    if upload is None:
        return Response(
            {"detail": "file is required"}, status=status.HTTP_400_BAD_REQUEST
        )
    try:
        result = import_products(store, upload)
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(
        {
            "store": store.slug,
            "created": result.created,
            "updated": result.updated,
            "errors": result.errors,
        }
    )


@api_view(["GET", "POST"])
@permission_classes([IsStaff])
def product_collection(request):
    """List the caller's products, or add one a manager owns."""
    if request.method == "GET":
        stores = stores_for(request.user)
        slug = request.query_params.get("store", "").strip()
        if slug:
            stores = stores.filter(slug=slug)
        products = (
            Product.objects.filter(store__in=stores)
            .select_related("store")
            .prefetch_related("barcodes", "detector_classes")
        )
        return Response(
            {
                "products": [
                    _product_payload(product, request.user) for product in products
                ]
            }
        )

    store, error = _store_for_write(request, request.data.get("store", ""))
    if error:
        return error
    values, errors = _read_product_input(request, store)
    if errors:
        return Response(
            {"detail": "check the product form", "fields": errors},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        with transaction.atomic():
            product = Product.objects.create(
                store=store,
                sku_code=values["sku_code"],
                name=values["name"],
                category=values["category"],
                price_paise=values["price_paise"],
                tax_rate=values["tax_rate"],
                active=values["active"],
            )
            _apply_barcodes(product, values["barcodes"])
            _apply_detector_classes(product, values["detector_classes"])
    except IntegrityError:
        return Response(
            {"detail": "that barcode is already used in this store"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return Response(_product_payload(product, request.user), status=201)


@api_view(["PATCH"])
@permission_classes([IsStaff])
def update_product(request, pk):
    product = (
        Product.objects.filter(pk=pk, store__in=stores_for(request.user))
        .select_related("store")
        .first()
    )
    if product is None:
        return Response({"detail": "not found"}, status=status.HTTP_404_NOT_FOUND)
    store, error = _store_for_write(request, product.store.slug)
    if error:
        return error

    values, errors = _read_product_input(request, store, product=product)
    if errors:
        return Response(
            {"detail": "check the product form", "fields": errors},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        with transaction.atomic():
            for field in ("sku_code", "name", "category", "price_paise", "tax_rate"):
                setattr(product, field, values[field])
            product.active = values["active"]
            product.save()
            _apply_barcodes(product, values["barcodes"])
            _apply_detector_classes(product, values["detector_classes"])
    except IntegrityError:
        return Response(
            {"detail": "that barcode is already used in this store"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return Response(_product_payload(product, request.user))


@api_view(["GET"])
@permission_classes([IsStaff])
def price_history(request, pk):
    product = (
        Product.objects.filter(pk=pk, store__in=stores_for(request.user))
        .select_related("store")
        .first()
    )
    if product is None:
        return Response({"detail": "not found"}, status=status.HTTP_404_NOT_FOUND)
    return Response(
        {
            "product": product.sku_code,
            "prices": [
                {
                    "price_paise": record.price_paise,
                    "valid_from": record.valid_from.isoformat(),
                }
                for record in product.price_history.all()
            ],
        }
    )
