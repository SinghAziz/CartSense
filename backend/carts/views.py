"""Device registration, shopping sessions and the live frame endpoint."""

import cv2
import numpy as np
from django.core.exceptions import RequestDataTooBig
from django.db.models import Count, Max, Q
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from carts.auth import IsDevice
from carts.crops import crop_jpeg
from carts.models import Device, ShoppingSession
from carts.perception import registry
from carts.presenters import session_payload, session_state
from carts.services import CartService
from catalogue.models import Product, Store

MAX_FRAME_BYTES = 3 * 1024 * 1024
HEARTBEAT_SECONDS = 5


def _catalogue_version(store):
    latest = store.products.aggregate(latest=Max("updated_at"))["latest"]
    return {
        "product_count": store.products.filter(active=True).count(),
        "updated_at": latest.isoformat() if latest else None,
    }


def _device_session(request, session_id):
    return ShoppingSession.objects.filter(
        session_id=session_id, device=request.user
    ).first()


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


@api_view(["GET"])
@permission_classes([AllowAny])
def store_list(_request):
    """Stores a shopper can pick. The cart QR is the production path; this is the demo path."""
    stores = Store.objects.annotate(
        active_products=Count("products", filter=Q(products__active=True))
    ).order_by("name")
    return Response(
        {
            "stores": [
                {
                    "slug": store.slug,
                    "name": store.name,
                    "location": store.location,
                    "currency": store.currency,
                    "active_products": store.active_products,
                }
                for store in stores
            ]
        }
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
        {**session_payload(session), "catalogue": _catalogue_version(store)},
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@permission_classes([IsDevice])
def session_detail(request, session_id):
    session = _device_session(request, session_id)
    if session is None:
        return Response({"detail": "not found"}, status=status.HTTP_404_NOT_FOUND)
    return Response(session_state(session))


@api_view(["POST"])
@permission_classes([IsDevice])
def submit_frame(request, session_id):
    """One JPEG body in; cart, bill and any new events out.

    The browser captures and encodes; Django runs the model. See ADR-0002.
    """
    session = _device_session(request, session_id)
    if session is None:
        return Response({"detail": "not found"}, status=status.HTTP_404_NOT_FOUND)
    if session.status != ShoppingSession.OPEN:
        return Response(
            {"detail": "session is closed", "session_status": session.status},
            status=status.HTTP_409_CONFLICT,
        )

    try:
        body = request.body
    except RequestDataTooBig:
        return Response(
            {"detail": "frame too large"}, status=status.HTTP_400_BAD_REQUEST
        )
    if not body:
        return Response(
            {"detail": "empty frame body"}, status=status.HTTP_400_BAD_REQUEST
        )
    if len(body) > MAX_FRAME_BYTES:
        return Response(
            {"detail": f"frame exceeds {MAX_FRAME_BYTES} bytes"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    frame = cv2.imdecode(np.frombuffer(body, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        return Response(
            {"detail": "body is not a decodable image"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    runner = registry.get(session)
    result = runner.process(frame)

    cart = CartService(session)
    new_events = []
    for event in result.events:
        crop = crop_jpeg(result.frame, result.bboxes.get(event.track_id))
        applied = cart.submit(event, crop_jpeg=crop)
        new_events.append(
            {
                "event_id": event.event_id,
                "event_type": event.event_type,
                "state": event.state,
                "sku_code": event.sku_id,
                "applied": applied,
            }
        )

    last_touch = session.last_frame_at
    if (
        last_touch is None
        or (timezone.now() - last_touch).total_seconds() >= HEARTBEAT_SECONDS
    ):
        session.touch_frame()

    return Response({**session_state(session), "new_events": new_events})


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
