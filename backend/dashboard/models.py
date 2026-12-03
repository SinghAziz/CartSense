"""Roles for staff users.

A role row either names one store (`store_manager` or `staff`) or is a
`platform_admin` row with no store. Store scoping reads these rows; there is no
second place that decides who can see what.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from catalogue.models import Store


class StoreRole(models.Model):
    class Role(models.TextChoices):
        PLATFORM_ADMIN = "platform_admin", "Platform admin"
        STORE_MANAGER = "store_manager", "Store manager"
        STAFF = "staff", "Staff"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="store_roles"
    )
    store = models.ForeignKey(
        Store, on_delete=models.CASCADE, null=True, blank=True, related_name="roles"
    )
    role = models.CharField(max_length=20, choices=Role.choices)

    class Meta:
        ordering = ["user__username", "store__slug", "role"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "store"], name="one_role_per_user_per_store"
            ),
            models.CheckConstraint(
                condition=(
                    Q(role="platform_admin", store__isnull=True)
                    | Q(role__in=["store_manager", "staff"], store__isnull=False)
                ),
                name="role_matches_store",
            ),
        ]

    def __str__(self):
        return f"{self.user} {self.role} @ {self.store or 'platform'}"
