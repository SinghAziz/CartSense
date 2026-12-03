"""Device registration and shopping sessions.

A Device is the shopper's phone (ADR-0001). It carries no store: a session does.
"""

import hashlib
import secrets
import uuid

from django.db import models
from django.utils import timezone

from catalogue.models import Product, Store


def hash_token(raw):
    """Only the hash is stored; the raw token is shown to the device once."""
    return hashlib.sha256(raw.encode()).hexdigest()


class Device(models.Model):
    device_id = models.CharField(max_length=64, unique=True)
    token_hash = models.CharField(max_length=64, unique=True)
    app_version = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # DRF treats request.user as this object; these two flags keep IsAuthenticated honest.
    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False

    @classmethod
    def register(cls, app_version=""):
        raw_token = secrets.token_urlsafe(32)
        device = cls.objects.create(
            device_id=uuid.uuid4().hex,
            token_hash=hash_token(raw_token),
            app_version=app_version,
        )
        return device, raw_token

    @classmethod
    def by_token(cls, raw_token):
        if not raw_token:
            return None
        return cls.objects.filter(token_hash=hash_token(raw_token)).first()

    def __str__(self):
        return self.device_id


class ShoppingSession(models.Model):
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    STATUS_CHOICES = [(OPEN, "Open"), (CLOSED, "Closed")]

    session_id = models.CharField(max_length=32, unique=True)
    store = models.ForeignKey(Store, on_delete=models.PROTECT, related_name="sessions")
    device = models.ForeignKey(
        Device, on_delete=models.PROTECT, related_name="sessions"
    )
    status = models.CharField(max_length=8, choices=STATUS_CHOICES, default=OPEN)
    started_at = models.DateTimeField(auto_now_add=True)
    last_frame_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self):
        return f"{self.session_id} ({self.store.slug})"

    @classmethod
    def start(cls, store, device):
        return cls.objects.create(
            session_id="S-" + uuid.uuid4().hex[:10], store=store, device=device
        )

    def touch_frame(self):
        """Heartbeat for FR-09 device health. Callers batch this; do not write per frame."""
        self.last_frame_at = timezone.now()
        self.save(update_fields=["last_frame_at"])

    def close(self):
        self.status = self.CLOSED
        self.closed_at = timezone.now()
        self.save(update_fields=["status", "closed_at"])


class CartEvent(models.Model):
    """What the camera claimed, kept as written. Resolving an event never rewrites it."""

    class Type(models.TextChoices):
        ADD = "ADD", "Add"
        REMOVE = "REMOVE", "Remove"
        UNKNOWN = "UNKNOWN", "Unknown"

    class State(models.TextChoices):
        OBSERVED = "OBSERVED", "Observed"
        TRACKED = "TRACKED", "Tracked"
        CANDIDATE_ADD = "CANDIDATE_ADD", "Candidate add"
        CANDIDATE_REMOVE = "CANDIDATE_REMOVE", "Candidate remove"
        ACCEPTED = "ACCEPTED", "Accepted"
        NEEDS_REVIEW = "NEEDS_REVIEW", "Needs review"
        REJECTED = "REJECTED", "Rejected"

    class Processing(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPLIED = "APPLIED", "Applied"
        HELD = "HELD", "Held"
        DISCARDED = "DISCARDED", "Discarded"

    class Resolution(models.TextChoices):
        AUTO = "AUTO", "Auto"
        MANUAL = "MANUAL", "Manual"

    event_id = models.CharField(max_length=40)
    session = models.ForeignKey(
        ShoppingSession, on_delete=models.CASCADE, related_name="events"
    )
    event_type = models.CharField(max_length=8, choices=Type.choices)
    state = models.CharField(max_length=20, choices=State.choices)
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    # The camera's original claim, preserved when a person corrects the event.
    original_product = models.ForeignKey(
        Product, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    original_event_type = models.CharField(max_length=8, blank=True)
    detector_score = models.FloatField(null=True, blank=True)
    detector_label = models.CharField(max_length=80, blank=True)
    verification = models.CharField(max_length=24, blank=True)
    evidence = models.TextField(blank=True)
    dedupe_key = models.CharField(max_length=200, blank=True)
    frame_idx = models.IntegerField(null=True, blank=True)
    media_time_s = models.FloatField(null=True, blank=True)
    observed_at = models.DateTimeField(null=True, blank=True)
    processing_status = models.CharField(
        max_length=10, choices=Processing.choices, default=Processing.PENDING
    )
    resolution = models.CharField(
        max_length=8, choices=Resolution.choices, default=Resolution.AUTO
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["session", "event_id"], name="unique_event_per_session"
            )
        ]
        indexes = [models.Index(fields=["session", "dedupe_key"])]

    def __str__(self):
        return f"{self.event_id} {self.event_type} {self.state}"


class CartLine(models.Model):
    """A product and quantity in the cart, carrying the price it was billed at."""

    session = models.ForeignKey(
        ShoppingSession, on_delete=models.CASCADE, related_name="lines"
    )
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="cart_lines"
    )
    qty = models.PositiveIntegerField()
    unit_price_paise = models.BigIntegerField()
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2)
    name_snapshot = models.CharField(max_length=200)

    class Meta:
        ordering = ["product__sku_code"]
        constraints = [
            models.UniqueConstraint(
                fields=["session", "product"], name="one_line_per_product_per_session"
            ),
            models.CheckConstraint(
                condition=models.Q(qty__gt=0), name="cart_line_qty_positive"
            ),
        ]

    def __str__(self):
        return f"{self.product.sku_code} x{self.qty}"


class Exception(models.Model):
    """An open question about one Cart Event that a person must answer."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        RESOLVED = "RESOLVED", "Resolved"
        REJECTED = "REJECTED", "Rejected"

    class Resolution(models.TextChoices):
        NONE = "NONE", "None"
        CONFIRM = "CONFIRM", "Confirm"
        CORRECT = "CORRECT", "Correct"
        REJECT = "REJECT", "Reject"

    event = models.OneToOneField(
        CartEvent, on_delete=models.CASCADE, related_name="exception"
    )
    reason = models.CharField(max_length=200)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.OPEN
    )
    resolution = models.CharField(
        max_length=8, choices=Resolution.choices, default=Resolution.NONE
    )
    resolved_product = models.ForeignKey(
        Product, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    resolved_event_type = models.CharField(max_length=8, blank=True)
    resolved_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    # One deliberate exception to "frames die in RAM": a bounded 200x200 crop that
    # lets a reviewer see what the camera saw. Deleted 24 h after resolution.
    crop = models.CharField(max_length=200, blank=True)
    crop_deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.event.event_id}: {self.reason}"


class Transaction(models.Model):
    """The frozen bill at the moment a session closed.

    No money moves here (ADR-0003); this records what was verified and for how
    much, so the cart cannot drift after closure.
    """

    session = models.OneToOneField(
        ShoppingSession, on_delete=models.PROTECT, related_name="transaction"
    )
    subtotal_paise = models.BigIntegerField()
    tax_paise = models.BigIntegerField()
    total_paise = models.BigIntegerField()
    verification_status = models.CharField(max_length=20)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.session.session_id} {self.total_paise}"


class Payment(models.Model):
    """One provider attempt for one closed transaction.

    One-to-one with Transaction so two concurrent requests cannot charge twice.
    Payment status never feeds back into bill or transaction totals (ADR-0003).
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SUCCEEDED = "SUCCEEDED", "Succeeded"
        FAILED = "FAILED", "Failed"

    transaction = models.OneToOneField(
        Transaction, on_delete=models.CASCADE, related_name="payment"
    )
    provider = models.CharField(max_length=40)
    amount_paise = models.BigIntegerField()
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING
    )
    provider_ref = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.provider} {self.status} {self.amount_paise}"


class AuditLog(models.Model):
    """Append-only record of every decision that touched the cart."""

    session = models.ForeignKey(
        ShoppingSession, on_delete=models.CASCADE, related_name="audit"
    )
    event = models.ForeignKey(
        CartEvent, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    action = models.CharField(max_length=40)
    detail = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return self.action
