"""Staff exception queue and resolution, scoped to the caller's stores."""

from django.http import FileResponse
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from carts.crops import crop_file
from carts.models import ShoppingSession
from carts.models import Exception as ReviewException
from carts.perception import registry
from carts.presenters import exception_payload, session_state
from carts.services import CartError, CartService
from dashboard.permissions import IsStaff, stores_for

MODIFYING_ACTIONS = ("confirm", "correct", "reject")


def _scoped_exceptions(user, store_slug=""):
    reviews = ReviewException.objects.filter(
        event__session__store__in=stores_for(user)
    ).select_related("event__product", "event__session__store", "resolved_product")
    return (
        reviews.filter(event__session__store__slug=store_slug)
        if store_slug
        else reviews
    )


@api_view(["GET"])
@permission_classes([IsStaff])
def exception_list(request):
    reviews = _scoped_exceptions(
        request.user, request.query_params.get("store", "").strip()
    )
    wanted = request.query_params.get("status", "open")
    if wanted == "open":
        reviews = reviews.filter(status=ReviewException.Status.OPEN)
    elif wanted == "resolved":
        reviews = reviews.exclude(status=ReviewException.Status.OPEN)
    return Response({"exceptions": [exception_payload(r) for r in reviews]})


@api_view(["GET"])
@permission_classes([IsStaff])
def exception_crop(request, pk):
    review = _scoped_exceptions(request.user).filter(pk=pk).first()
    path = crop_file(review) if review else None
    if path is None or not path.is_file():
        return Response({"detail": "crop not found"}, status=status.HTTP_404_NOT_FOUND)
    return FileResponse(path.open("rb"), content_type="image/jpeg")


@api_view(["POST"])
@permission_classes([IsStaff])
def resolve_exception(request, pk):
    """Confirm, correct to another SKU, or reject. Evidence is never rewritten."""
    review = _scoped_exceptions(request.user).filter(pk=pk).first()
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
    with registry.session_lock(session.session_id):
        session.refresh_from_db(fields=["status"])
        if session.status != ShoppingSession.OPEN:
            return Response(
                {"detail": "session is closed"}, status=status.HTTP_409_CONFLICT
            )
        review.refresh_from_db(fields=["status"])
        if review.status != ReviewException.Status.OPEN:
            return Response(
                {"detail": "exception is already resolved"},
                status=status.HTTP_409_CONFLICT,
            )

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
        payload = {
            "exception": exception_payload(review),
            "session": session_state(session),
        }
    return Response(payload)
