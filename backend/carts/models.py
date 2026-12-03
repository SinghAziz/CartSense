"""Device registration and shopping sessions.

A Device is the shopper's phone (ADR-0001). It carries no store: a session does.
"""

import hashlib
import secrets
import uuid

from django.db import models
from django.utils import timezone

from catalogue.models import Store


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
