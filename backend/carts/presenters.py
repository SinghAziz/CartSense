"""Wire shapes shared by the session endpoints and the frame endpoint."""

from carts.billing import compute_bill, open_exceptions
from carts.models import CartEvent, CartLine


def session_payload(session):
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


def cart_payload(session):
    lines = CartLine.objects.filter(session=session).select_related("product")
    return {
        "lines": [
            {
                "sku_code": line.product.sku_code,
                "name": line.name_snapshot,
                "qty": line.qty,
                "unit_price_paise": line.unit_price_paise,
                "line_total_paise": line.unit_price_paise * line.qty,
            }
            for line in lines
        ],
        "item_count": sum(line.qty for line in lines),
    }


def exception_payload(review):
    return {
        "id": review.id,
        "event_id": review.event.event_id,
        "session_id": review.event.session.session_id,
        "store": review.event.session.store.slug,
        "reason": review.reason,
        "status": review.status,
        "resolution": review.resolution,
        "resolved_sku_code": (
            review.resolved_product.sku_code if review.resolved_product else None
        ),
        "resolved_at": (review.resolved_at.isoformat() if review.resolved_at else None),
        "event_type": review.event.event_type,
        "sku_code": review.event.product.sku_code if review.event.product else None,
        "detector_score": review.event.detector_score,
        "evidence": review.event.evidence,
        "created_at": review.created_at.isoformat(),
        "has_crop": bool(review.crop),
    }


def session_state(session):
    return {
        "session": session_payload(session),
        "cart": cart_payload(session),
        "bill": compute_bill(session),
        "exceptions": [
            exception_payload(review) for review in open_exceptions(session)
        ],
        "recent_events": [
            {
                "event_id": event.event_id,
                "event_type": event.event_type,
                "state": event.state,
                "processing_status": event.processing_status,
                "sku_code": event.product.sku_code if event.product else None,
                "detector_score": event.detector_score,
            }
            for event in CartEvent.objects.filter(session=session)
            .select_related("product")
            .order_by("-created_at")[:10]
        ],
    }
