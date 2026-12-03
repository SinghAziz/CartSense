"""Device registration, shopping sessions and the live frame endpoint."""

from io import BytesIO

import cv2
import numpy as np
from django.core.exceptions import RequestDataTooBig
from django.db import IntegrityError, transaction as db_transaction
from django.db.models import Count, Max, Q
from django.utils import timezone
from PIL import Image
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from carts.billing import compute_bill
from carts.auth import IsDevice
from carts.crops import crop_jpeg
from carts.models import AuditLog, Device, Payment, ShoppingSession, Transaction
from carts.payments import get_provider, payment_payload
from carts.perception import registry
from carts.presenters import (
    exception_payload,
    open_exceptions,
    session_payload,
    session_state,
)
from carts.services import CartError, CartService
from catalogue.models import Product, Store

MAX_FRAME_BYTES = 3 * 1024 * 1024
# A byte cap does not cap pixels: a small solid JPEG can decode to a huge bitmap.
MAX_FRAME_PIXELS = 2_000_000
HEARTBEAT_SECONDS = 5


def _jpeg_size(body):
    """Read only the JPEG header. None means Pillow cannot see an image."""
    try:
        with Image.open(BytesIO(body)) as image:
            return image.size
    except (Image.DecompressionBombError, OSError, ValueError):
        return None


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
    size = _jpeg_size(body)
    if size is None:
        return Response(
            {"detail": "body is not a decodable image"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if size[0] * size[1] > MAX_FRAME_PIXELS:
        return Response(
            {"detail": f"frame exceeds {MAX_FRAME_PIXELS} pixels"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    frame = cv2.imdecode(np.frombuffer(body, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        return Response(
            {"detail": "body is not a decodable image"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Close and every cart write take this lock, so a bill cannot be frozen
    # between an in-flight frame's status check and its cart write.
    with registry.session_lock(session.session_id):
        session.refresh_from_db(fields=["status", "last_frame_at"])
        if session.status != ShoppingSession.OPEN:
            return Response(
                {"detail": "session is closed", "session_status": session.status},
                status=status.HTTP_409_CONFLICT,
            )

        runner = registry.get(session)
        result = runner.process(frame)

        cart = CartService(session)
        new_events = []
        for event in result.events:
            crop = crop_jpeg(
                result.frame, result.bboxes.get(event.track_id) or event.bbox
            )
            applied = cart.submit(event, crop_bytes=crop)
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

        payload = session_state(session)

    return Response({**payload, "new_events": new_events})


@api_view(["POST"])
@permission_classes([IsDevice])
def manual_event(request, session_id):
    """An operator's own claim, e.g. when the camera missed an item."""
    session = _device_session(request, session_id)
    if session is None:
        return Response({"detail": "not found"}, status=status.HTTP_404_NOT_FOUND)
    if session.status != ShoppingSession.OPEN:
        return Response(
            {"detail": "session is closed"}, status=status.HTTP_409_CONFLICT
        )
    event_type = str(request.data.get("event_type", "")).upper()
    sku_code = str(request.data.get("sku_code", ""))
    product = session.store.products.filter(sku_code=sku_code, active=True).first()
    if product is None:
        return Response(
            {"detail": f"unknown SKU for this store: {sku_code}"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    reason = str(request.data.get("reason", "")).strip() or "entered by the shopper"
    with registry.session_lock(session.session_id):
        session.refresh_from_db(fields=["status"])
        if session.status != ShoppingSession.OPEN:
            return Response(
                {"detail": "session is closed"}, status=status.HTTP_409_CONFLICT
            )
        try:
            CartService(session).manual_event(event_type, product, reason)
        except CartError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        payload = session_state(session)
    return Response(payload)


@api_view(["POST"])
@permission_classes([IsDevice])
def close_session(request, session_id):
    """Verify and close. An open exception blocks closure (FR-08)."""
    session = _device_session(request, session_id)
    if session is None:
        return Response({"detail": "not found"}, status=status.HTTP_404_NOT_FOUND)
    if session.status != ShoppingSession.OPEN:
        return Response(
            {"detail": "session is already closed"},
            status=status.HTTP_409_CONFLICT,
        )
    with registry.session_lock(session.session_id):
        with db_transaction.atomic():
            session = ShoppingSession.objects.select_for_update().get(pk=session.pk)
            if session.status != ShoppingSession.OPEN:
                return Response(
                    {"detail": "session is already closed"},
                    status=status.HTTP_409_CONFLICT,
                )
            unresolved = open_exceptions(session)
            if unresolved.exists():
                return Response(
                    {
                        "detail": "resolve open exceptions before checkout",
                        "exceptions": [exception_payload(r) for r in unresolved],
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            bill = compute_bill(session)
            session.close()
            record = Transaction.objects.create(
                session=session,
                subtotal_paise=bill["subtotal_paise"],
                tax_paise=bill["tax_paise"],
                total_paise=bill["total_paise"],
                verification_status=bill["status"],
            )
            AuditLog.objects.create(
                session=session,
                action="SESSION_CLOSED",
                detail={
                    "total_paise": bill["total_paise"],
                    "verification_status": bill["status"],
                },
            )
        registry.evict(session.session_id)
        payload = session_state(session)
    return Response(
        {
            **payload,
            "closed": True,
            "transaction": {
                "subtotal_paise": record.subtotal_paise,
                "tax_paise": record.tax_paise,
                "total_paise": record.total_paise,
                "verification_status": record.verification_status,
                "created_at": record.created_at.isoformat(),
            },
        }
    )


@api_view(["POST"])
@permission_classes([IsDevice])
def initiate_payment(request, session_id):
    """Start a payment for a closed transaction. The fake provider is a placeholder."""
    session = _device_session(request, session_id)
    if session is None:
        return Response({"detail": "not found"}, status=status.HTTP_404_NOT_FOUND)
    if session.status != ShoppingSession.CLOSED:
        return Response(
            {"detail": "close the session before paying"},
            status=status.HTTP_409_CONFLICT,
        )
    record = Transaction.objects.filter(session=session).first()
    if record is None:
        return Response(
            {"detail": "session has no closed transaction"},
            status=status.HTTP_409_CONFLICT,
        )

    existing = Payment.objects.filter(transaction=record).first()
    if existing is not None:
        return Response(
            {"payment": payment_payload(existing), "already_initiated": True}
        )
    try:
        with db_transaction.atomic():
            payment = get_provider().initiate(record)
    except IntegrityError:
        # Two concurrent requests: the unique transaction FK picked one winner.
        payment = Payment.objects.get(transaction=record)
        return Response(
            {"payment": payment_payload(payment), "already_initiated": True}
        )
    return Response({"payment": payment_payload(payment)}, status=201)


@api_view(["GET"])
@permission_classes([IsDevice])
def session_events(request, session_id):
    session = _device_session(request, session_id)
    if session is None:
        return Response({"detail": "not found"}, status=status.HTTP_404_NOT_FOUND)
    return Response(
        {
            "events": [
                {
                    "event_id": event.event_id,
                    "event_type": event.event_type,
                    "state": event.state,
                    "processing_status": event.processing_status,
                    "sku_code": event.product.sku_code if event.product else None,
                    "detector_score": event.detector_score,
                    "evidence": event.evidence,
                    "created_at": event.created_at.isoformat(),
                }
                for event in session.events.select_related("product")
            ]
        }
    )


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
