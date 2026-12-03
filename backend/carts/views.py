"""Device registration and session endpoints."""

from django.db.models import Max
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from carts.auth import IsDevice
from carts.models import Device, ShoppingSession
from catalogue.models import Product, Store


def _catalogue_version(store):
    latest = store.products.aggregate(latest=Max("updated_at"))["latest"]
    return {
        "product_count": store.products.filter(active=True).count(),
        "updated_at": latest.isoformat() if latest else None,
    }


def _session_payload(session):
    return {
        "session_id": session.session_id,
        "store": session.store.slug,
        "device_id": session.device.device_id,
        "status": session.status,
        "started_at": session.started_at.isoformat(),
        "last_frame_at": (
            session.last_frame_at.isoformat() if session.last_frame_at else None
        ),
    }


@api_view(["POST"])
@permission_classes([AllowAny])
def register_device(request):
    """Issue a device a token, once. shortcut: no rate limiting; add it before any public deploy."""
    app_version = str(request.data.get("app_version", ""))[:40]
    device, raw_token = Device.register(app_version=app_version)
    return Response(
        {"device_id": device.device_id, "token": raw_token},
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([IsDevice])
def start_session(request):
    store = Store.objects.filter(slug=request.data.get("store", "")).first()
    if store is None:
        return Response({"detail": "unknown store"}, status=status.HTTP_400_BAD_REQUEST)
    if not store.products.filter(active=True).exists():
        return Response(
            {"detail": "store has no active products"},
            status=status.HTTP_409_CONFLICT,
        )
    session = ShoppingSession.start(store=store, device=request.user)
    return Response(
        {**_session_payload(session), "catalogue": _catalogue_version(store)},
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@permission_classes([IsDevice])
def session_detail(request, session_id):
    session = ShoppingSession.objects.filter(
        session_id=session_id, device=request.user
    ).first()
    if session is None:
        return Response({"detail": "not found"}, status=status.HTTP_404_NOT_FOUND)
    return Response(_session_payload(session))


@api_view(["GET"])
@permission_classes([IsDevice])
def store_catalogue(request, slug):
    """What the phone needs after FR-01: this store's active products and prices."""
    store = Store.objects.filter(slug=slug).first()
    if store is None:
        return Response({"detail": "unknown store"}, status=404)
    products = Product.objects.filter(store=store, active=True).prefetch_related(
        "barcodes", "detector_classes"
    )
    return Response(
        {
            "store": store.slug,
            "currency": store.currency,
            "products": [
                {
                    "sku_code": product.sku_code,
                    "name": product.name,
                    "category": product.category,
                    "price_paise": product.price_paise,
                    "tax_rate": str(product.tax_rate),
                    "barcodes": [b.barcode for b in product.barcodes.all()],
                    "detector_classes": [
                        d.label for d in product.detector_classes.all()
                    ],
                }
                for product in products
            ],
        }
    )
