"""Staff exception queue and resolution.

shortcut: any authenticated non-device user may resolve, and every store is
visible. Ticket 10 adds roles and store scoping; do not deploy this boundary as is.
"""

from django.http import FileResponse
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from carts.crops import crop_file
from carts.models import Device
from carts.models import Exception as ReviewException
from carts.presenters import exception_payload, session_state
from carts.services import CartError, CartService

MODIFYING_ACTIONS = ("confirm", "correct", "reject")


def _is_staff_caller(request):
    return not isinstance(request.user, Device)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def exception_list(request):
    if not _is_staff_caller(request):
        return Response({"detail": "staff only"}, status=status.HTTP_403_FORBIDDEN)
    reviews = ReviewException.objects.select_related(
        "event__product", "event__session__store"
    )
    wanted = request.query_params.get("status", "open")
    if wanted == "open":
        reviews = reviews.filter(status=ReviewException.Status.OPEN)
    elif wanted == "resolved":
        reviews = reviews.exclude(status=ReviewException.Status.OPEN)
    store = request.query_params.get("store")
    if store:
        reviews = reviews.filter(event__session__store__slug=store)
    return Response({"exceptions": [exception_payload(r) for r in reviews]})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def exception_crop(request, pk):
    if not _is_staff_caller(request):
        return Response({"detail": "staff only"}, status=status.HTTP_403_FORBIDDEN)
    review = ReviewException.objects.filter(pk=pk).first()
    path = crop_file(review) if review else None
    if path is None or not path.is_file():
        return Response({"detail": "crop not found"}, status=status.HTTP_404_NOT_FOUND)
    return FileResponse(path.open("rb"), content_type="image/jpeg")


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def resolve_exception(request, pk):
    """Confirm, correct to another SKU, or reject. Evidence is never rewritten."""
    if not _is_staff_caller(request):
        return Response({"detail": "staff only"}, status=status.HTTP_403_FORBIDDEN)
    review = (
        ReviewException.objects.select_related(
            "event__session__store", "event__product"
        )
        .filter(pk=pk)
        .first()
    )
    if review is None:
        return Response({"detail": "not found"}, status=status.HTTP_404_NOT_FOUND)
    if review.status != ReviewException.Status.OPEN:
        return Response(
            {"detail": "exception is already resolved"},
            status=status.HTTP_409_CONFLICT,
        )

    action = str(request.data.get("action", "")).lower()
    reason = str(request.data.get("reason", "")).strip()
    if action not in MODIFYING_ACTIONS:
        return Response(
            {"detail": "action must be confirm, correct or reject"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not reason:
        return Response(
            {"detail": "a reason is required"}, status=status.HTTP_400_BAD_REQUEST
        )

    session = review.event.session
    cart = CartService(session)
    try:
        if action == "reject":
            cart.reject(review.event.event_id, reason, by=request.user)
        else:
            product = review.event.product
            sku_code = str(request.data.get("sku_code", "")).strip()
            if sku_code:
                product = session.store.products.filter(
                    sku_code=sku_code, active=True
                ).first()
                if product is None:
                    return Response(
                        {"detail": f"unknown SKU for this store: {sku_code}"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            event_type = request.data.get("event_type") or review.event.event_type
            cart.confirm(
                review.event.event_id,
                reason,
                product=product,
                event_type=event_type,
                by=request.user,
            )
    except CartError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    review.refresh_from_db()
    return Response(
        {
            "exception": exception_payload(review),
            "session": session_state(session),
        }
    )
