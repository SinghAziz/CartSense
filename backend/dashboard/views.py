"""Staff session login and store-scoped reads for the dashboard."""

import csv
import io

from django.contrib.auth import authenticate, login, logout
from django.db.models import Count
from django.http import HttpResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from carts.billing import compute_bill, open_exceptions
from carts.models import CartEvent, Payment, ShoppingSession, Transaction
from carts.models import Exception as ReviewException
from dashboard.permissions import (
    IsStaff,
    can_manage_store,
    is_staff_user,
    stores_for,
    user_payload,
)


@ensure_csrf_cookie
@api_view(["POST"])
@permission_classes([AllowAny])
def staff_login(request):
    username = str(request.data.get("username", ""))
    password = str(request.data.get("password", ""))
    user = authenticate(request, username=username, password=password)
    if user is None or not is_staff_user(user):
        return Response(
            {"detail": "invalid credentials"}, status=status.HTTP_400_BAD_REQUEST
        )
    login(request, user)
    return Response({"authenticated": True, **user_payload(user)})


@api_view(["POST"])
@permission_classes([IsStaff])
def staff_logout(request):
    logout(request)
    return Response({"detail": "signed out"})


@ensure_csrf_cookie
@api_view(["GET"])
@permission_classes([AllowAny])
def staff_session(request):
    if is_staff_user(request.user):
        return Response({"authenticated": True, **user_payload(request.user)})
    return Response({"authenticated": False})


def _store_filter(request):
    """The optional ?store= the platform admin uses to switch stores."""
    return request.query_params.get("store", "").strip()


def _payment_status(session):
    record = Transaction.objects.filter(session=session).first()
    if record is None:
        return "NONE"
    payment = Payment.objects.filter(transaction=record).first()
    return payment.status if payment else "UNPAID"


def _scoped_stores(request):
    stores = stores_for(request.user)
    slug = _store_filter(request)
    return stores.filter(slug=slug) if slug else stores


@api_view(["GET"])
@permission_classes([IsStaff])
def store_choices(request):
    return Response(
        {
            "stores": [
                {
                    "slug": store.slug,
                    "name": store.name,
                    "location": store.location,
                    "can_manage": can_manage_store(request.user, store),
                }
                for store in stores_for(request.user)
            ]
        }
    )


@api_view(["GET"])
@permission_classes([IsStaff])
def session_list(request):
    sessions = ShoppingSession.objects.filter(
        store__in=_scoped_stores(request)
    ).select_related("store")
    wanted = request.query_params.get("status", "")
    if wanted in (ShoppingSession.OPEN, ShoppingSession.CLOSED):
        sessions = sessions.filter(status=wanted)
    return Response(
        {
            "sessions": [
                {
                    "session_id": session.session_id,
                    "store": session.store.slug,
                    "status": session.status,
                    "started_at": session.started_at.isoformat(),
                    "closed_at": (
                        session.closed_at.isoformat() if session.closed_at else None
                    ),
                    "total_paise": compute_bill(session)["total_paise"],
                    "exception_count": open_exceptions(session).count(),
                    "payment_status": _payment_status(session),
                }
                for session in sessions
            ]
        }
    )


@api_view(["GET"])
@permission_classes([IsStaff])
def session_review(request, session_id):
    session = (
        ShoppingSession.objects.filter(
            session_id=session_id, store__in=stores_for(request.user)
        )
        .select_related("store")
        .first()
    )
    if session is None:
        return Response({"detail": "not found"}, status=status.HTTP_404_NOT_FOUND)

    events = [
        {
            "event_id": event.event_id,
            "event_type": event.event_type,
            "state": event.state,
            "processing_status": event.processing_status,
            "sku_code": event.product.sku_code if event.product else None,
            "original_sku_code": (
                event.original_product.sku_code if event.original_product else None
            ),
            "detector_score": event.detector_score,
            "detector_label": event.detector_label,
            "evidence": event.evidence,
            "resolution": event.resolution,
            "created_at": event.created_at.isoformat(),
            "exception": (
                {
                    "id": event.exception.id,
                    "status": event.exception.status,
                    "resolution": event.exception.resolution,
                    "resolved_at": (
                        event.exception.resolved_at.isoformat()
                        if event.exception.resolved_at
                        else None
                    ),
                }
                if hasattr(event, "exception")
                else None
            ),
        }
        for event in CartEvent.objects.filter(session=session).select_related(
            "product", "original_product", "exception"
        )
    ]
    audit = [
        {
            "action": entry.action,
            "detail": entry.detail,
            "created_at": entry.created_at.isoformat(),
        }
        for entry in session.audit.all()
    ]
    return Response(
        {
            "session": {
                "session_id": session.session_id,
                "store": session.store.slug,
                "status": session.status,
                "started_at": session.started_at.isoformat(),
                "closed_at": (
                    session.closed_at.isoformat() if session.closed_at else None
                ),
            },
            "bill": compute_bill(session),
            "payment_status": _payment_status(session),
            "events": events,
            "audit": audit,
        }
    )


@api_view(["GET"])
@permission_classes([IsStaff])
def sessions_csv(request):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "session_id",
            "store",
            "status",
            "started_at",
            "closed_at",
            "total_paise",
            "bill_status",
            "exception_count",
            "payment_status",
        ]
    )
    sessions = ShoppingSession.objects.filter(
        store__in=_scoped_stores(request)
    ).select_related("store")
    for session in sessions:
        bill = compute_bill(session)
        writer.writerow(
            [
                session.session_id,
                session.store.slug,
                session.status,
                session.started_at.isoformat(),
                session.closed_at.isoformat() if session.closed_at else "",
                bill["total_paise"],
                bill["status"],
                open_exceptions(session).count(),
                _payment_status(session),
            ]
        )
    response = HttpResponse(buffer.getvalue(), content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="sessions.csv"'
    return response


@api_view(["GET"])
@permission_classes([IsStaff])
def overview(request):
    sessions = ShoppingSession.objects.filter(store__in=stores_for(request.user))
    exceptions = ReviewException.objects.filter(event__session__in=sessions)
    failures = (
        exceptions.filter(status=ReviewException.Status.OPEN)
        .values("event__detector_label")
        .annotate(count=Count("id"))
        .order_by("-count")
    )
    return Response(
        {
            "open_sessions": sessions.filter(status=ShoppingSession.OPEN).count(),
            "closed_sessions": sessions.filter(status=ShoppingSession.CLOSED).count(),
            "open_exceptions": exceptions.filter(
                status=ReviewException.Status.OPEN
            ).count(),
            "closed_transactions": Transaction.objects.filter(
                session__in=sessions
            ).count(),
            "failures_by_label": [
                {
                    "label": row["event__detector_label"] or "unknown",
                    "count": row["count"],
                }
                for row in failures
            ],
            "recent_failures": [
                {
                    "id": review.id,
                    "store": review.event.session.store.slug,
                    "event_type": review.event.event_type,
                    "detector_label": review.event.detector_label,
                    "detector_score": review.event.detector_score,
                    "created_at": review.created_at.isoformat(),
                }
                for review in exceptions.filter(status=ReviewException.Status.OPEN)
                .select_related("event__session__store")
                .order_by("-created_at")[:10]
            ],
        }
    )
