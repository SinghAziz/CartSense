"""The authoritative digital cart.

Only accepted Cart Events change it. Raw detections never do. Every decision that
touches a cart line writes an AuditLog row, and a CartEvent is never rewritten
in a way that loses the camera's original claim.

This is the port of ml/cart/session.py's rules onto the ORM. The in-memory class
stays only as the local ML console's cart; it is not authoritative.
"""

import datetime as dt
import uuid

from django.db import transaction
from django.utils import timezone

from carts.crops import save_crop
from carts.models import AuditLog, CartEvent, CartLine, ShoppingSession
from carts.models import Exception as ReviewException

MODIFYING_TYPES = (CartEvent.Type.ADD, CartEvent.Type.REMOVE)


class CartError(ValueError):
    """A request the cart rules refuse. Callers turn this into a 400."""


def _observed_at(timestamp):
    if not timestamp:
        return None
    try:
        return dt.datetime.fromisoformat(str(timestamp))
    except ValueError:
        return None


class CartService:
    """Cart rules for one shopping session."""

    def __init__(self, session):
        self.session = session

    # ---------------------------------------------------------------- reads

    def lines(self):
        return CartLine.objects.filter(session=self.session).select_related("product")

    def pending(self):
        return CartEvent.objects.filter(
            session=self.session,
            state=CartEvent.State.NEEDS_REVIEW,
            exception__status=ReviewException.Status.OPEN,
        )

    def item_counts(self):
        return {line.product.sku_code: line.qty for line in self.lines()}

    # --------------------------------------------------------------- writes

    def submit(self, event, crop_bytes=None):
        """Record an incoming Cart Event and apply it only if it is already accepted."""
        self._ensure_open()
        with transaction.atomic():
            if self._is_duplicate(event):
                self._audit(
                    "DUPLICATE_IGNORED",
                    event_id=event.event_id,
                    dedupe_key=event.dedupe_key or "",
                )
                return False

            product = self._product_for(getattr(event, "sku_id", None))
            row = CartEvent.objects.create(
                event_id=event.event_id,
                session=self.session,
                event_type=event.event_type,
                state=event.state,
                product=product,
                original_product=product,
                original_event_type=event.event_type,
                detector_score=getattr(event, "detector_confidence", None),
                detector_label=getattr(event, "detector_label", "") or "",
                verification=getattr(event, "verification", "") or "",
                evidence=getattr(event, "evidence", "") or "",
                dedupe_key=getattr(event, "dedupe_key", "") or "",
                frame_idx=getattr(event, "frame_idx", None),
                media_time_s=getattr(event, "media_time_s", None),
                observed_at=_observed_at(getattr(event, "timestamp", None)),
                resolution=(
                    CartEvent.Resolution.MANUAL
                    if getattr(event, "verification", "") == "MANUAL"
                    else CartEvent.Resolution.AUTO
                ),
            )
            self._audit(
                "EVENT_RECEIVED",
                row,
                type=row.event_type,
                state=row.state,
                product=row.product.sku_code if row.product else None,
            )

            if row.state == CartEvent.State.ACCEPTED:
                if row.product_id is not None:
                    return self._apply(row)
                # An "accepted" event with no resolvable product is a contradiction in the
                # producer. Never crash the frame stream over it, and never bill it.
                row.state = CartEvent.State.NEEDS_REVIEW
                row.evidence = (
                    f"{row.evidence} | accepted event carried no resolvable product"
                )
                row.save(update_fields=["state", "evidence"])
                self._audit("ACCEPTED_WITHOUT_PRODUCT", row, event_id=row.event_id)

            row.processing_status = (
                CartEvent.Processing.DISCARDED
                if row.state == CartEvent.State.REJECTED
                else CartEvent.Processing.HELD
            )
            row.save(update_fields=["processing_status"])
            if row.state == CartEvent.State.NEEDS_REVIEW:
                self._open_exception(
                    row, "unresolved or low-confidence event", crop_bytes=crop_bytes
                )
            return False

    def confirm(self, event_id, reason, product=None, event_type=None, by=None):
        """A person answers the question: accept it, possibly as a different product."""
        self._ensure_open()
        if not (reason or "").strip():
            raise CartError("a reason is required")
        row = self._get_event(event_id)
        if row.state != CartEvent.State.NEEDS_REVIEW:
            raise CartError("event is not awaiting review")

        chosen_product = product or row.product
        if chosen_product is None:
            raise CartError("choose a product to confirm")
        if chosen_product.store_id != self.session.store_id:
            raise CartError("product belongs to another store")

        chosen_type = event_type or row.event_type
        if chosen_type not in MODIFYING_TYPES:
            raise CartError("choose ADD or REMOVE to confirm")

        was_corrected = (
            chosen_product.id != row.original_product_id
            or chosen_type != row.original_event_type
        )
        old_product, old_type = row.product_id, row.event_type

        row.product = chosen_product
        row.event_type = chosen_type
        row.state = CartEvent.State.ACCEPTED
        row.resolution = CartEvent.Resolution.MANUAL
        row.save(update_fields=["product", "event_type", "state", "resolution"])

        self._close_exception(
            row,
            status=ReviewException.Status.RESOLVED,
            resolution=(
                ReviewException.Resolution.CORRECT
                if was_corrected
                else ReviewException.Resolution.CONFIRM
            ),
            product=chosen_product,
            event_type=chosen_type,
            by=by,
        )
        self._audit(
            "MANUAL_CONFIRM",
            row,
            reason=reason,
            old_product=old_product,
            new_product=chosen_product.sku_code,
            old_type=old_type,
            new_type=chosen_type,
        )
        return self._apply(row)

    def reject(self, event_id, reason, by=None):
        self._ensure_open()
        if not (reason or "").strip():
            raise CartError("a reason is required")
        row = self._get_event(event_id)
        if row.processing_status == CartEvent.Processing.APPLIED:
            raise CartError("already applied; use a corrective event")
        row.state = CartEvent.State.REJECTED
        row.processing_status = CartEvent.Processing.DISCARDED
        row.resolution = CartEvent.Resolution.MANUAL
        row.save(update_fields=["state", "processing_status", "resolution"])
        self._close_exception(
            row,
            status=ReviewException.Status.REJECTED,
            resolution=ReviewException.Resolution.REJECT,
            product=None,
            event_type="",
            by=by,
        )
        self._audit("MANUAL_REJECT", row, reason=reason)

    def manual_event(self, event_type, product, reason):
        """An operator's own claim, e.g. from a single image that has no temporal evidence."""
        self._ensure_open()
        if event_type not in MODIFYING_TYPES:
            raise CartError("choose ADD or REMOVE")
        if product.store_id != self.session.store_id:
            raise CartError("product belongs to another store")
        row = CartEvent.objects.create(
            event_id="E-" + uuid.uuid4().hex[:8],
            session=self.session,
            event_type=event_type,
            state=CartEvent.State.NEEDS_REVIEW,
            product=product,
            original_product=product,
            original_event_type=event_type,
            verification="MANUAL",
            evidence=f"manually created: {reason}",
            resolution=CartEvent.Resolution.MANUAL,
            observed_at=timezone.now(),
        )
        self._audit("MANUAL_CREATE", row, type=event_type, product=product.sku_code)
        self._open_exception(row, "manually created event needs confirmation")
        return self.confirm(
            row.event_id, reason, product=product, event_type=event_type
        )

    # -------------------------------------------------------------- internals

    def _ensure_open(self):
        if self.session.status != ShoppingSession.OPEN:
            raise CartError("session is closed")

    def _apply(self, row):
        with transaction.atomic():
            locked = CartEvent.objects.select_for_update().get(pk=row.pk)
            if locked.processing_status == CartEvent.Processing.APPLIED:
                self._audit("REPLAY_IGNORED", locked)
                return False
            if (
                locked.state != CartEvent.State.ACCEPTED
                or locked.product_id is None
                or locked.event_type not in MODIFYING_TYPES
            ):
                raise CartError(
                    "only ACCEPTED ADD/REMOVE events with a product can modify the cart"
                )

            if locked.event_type == CartEvent.Type.ADD:
                self._add(locked)
            elif not self._remove(locked):
                return False

            locked.processing_status = CartEvent.Processing.APPLIED
            locked.save(update_fields=["processing_status"])
            self._audit(
                "APPLIED",
                locked,
                type=locked.event_type,
                product=locked.product.sku_code,
                resolution=locked.resolution,
            )
            return True

    def _add(self, row):
        line, created = CartLine.objects.get_or_create(
            session=self.session,
            product=row.product,
            defaults={
                "qty": 1,
                # Snapshot: a later price change must not rewrite this cart (ADR-0004).
                "unit_price_paise": row.product.price_paise,
                "tax_rate": row.product.tax_rate,
                "name_snapshot": row.product.name,
            },
        )
        if not created:
            line.qty += 1
            line.save(update_fields=["qty"])

    def _remove(self, row):
        line = CartLine.objects.filter(
            session=self.session, product=row.product
        ).first()
        if line is None:
            row.state = CartEvent.State.NEEDS_REVIEW
            row.processing_status = CartEvent.Processing.HELD
            row.evidence = f"{row.evidence} | removal exceeds cart quantity"
            row.save(update_fields=["state", "processing_status", "evidence"])
            self._open_exception(row, "removal exceeds cart quantity")
            self._audit("REMOVE_REFUSED", row, product=row.product.sku_code)
            return False

        if line.qty == 1:
            line.delete()
        else:
            line.qty -= 1
            line.save(update_fields=["qty"])
        return True

    def _get_event(self, event_id):
        row = CartEvent.objects.filter(session=self.session, event_id=event_id).first()
        if row is None:
            raise CartError(f"unknown event: {event_id}")
        return row

    def _product_for(self, sku_code):
        if not sku_code:
            return None
        return self.session.store.products.filter(sku_code=sku_code).first()

    def _is_duplicate(self, event):
        by_id = CartEvent.objects.filter(
            session=self.session, event_id=event.event_id
        ).exists()
        dedupe_key = getattr(event, "dedupe_key", "") or ""
        by_key = (
            bool(dedupe_key)
            and CartEvent.objects.filter(
                session=self.session, dedupe_key=dedupe_key
            ).exists()
        )
        return by_id or by_key

    def _open_exception(self, row, reason, crop_bytes=None):
        review, created = ReviewException.objects.get_or_create(
            event=row, defaults={"reason": reason}
        )
        if not created and review.status != ReviewException.Status.OPEN:
            review.status = ReviewException.Status.OPEN
            review.resolution = ReviewException.Resolution.NONE
            review.reason = reason
            review.save(update_fields=["status", "resolution", "reason"])
        if crop_bytes and not review.crop:
            # Only write the file if the transaction commits, so a rollback
            # cannot leave an unreferenced crop behind.
            transaction.on_commit(lambda: save_crop(review, crop_bytes))

    def _close_exception(self, row, status, resolution, product, event_type, by):
        review = ReviewException.objects.filter(event=row).first()
        if review is None:
            review = ReviewException(event=row, reason="resolved by a person")
        review.status = status
        review.resolution = resolution
        review.resolved_product = product
        review.resolved_event_type = event_type
        review.resolved_by = by
        review.resolved_at = timezone.now()
        review.save()

    def _audit(self, action, row=None, **detail):
        AuditLog.objects.create(
            session=self.session,
            event=row,
            action=action,
            detail=detail,
        )
