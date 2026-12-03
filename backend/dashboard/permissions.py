"""Who may see which store. Every staff query goes through here."""

from carts.models import Device
from catalogue.models import Store
from dashboard.models import StoreRole
from rest_framework.permissions import BasePermission


def is_staff_user(user):
    if not user or not user.is_authenticated or isinstance(user, Device):
        return False
    return user.is_superuser or user.store_roles.exists()


def is_platform_admin(user):
    if not user or not user.is_authenticated or isinstance(user, Device):
        return False
    return (
        user.is_superuser
        or user.store_roles.filter(role=StoreRole.Role.PLATFORM_ADMIN).exists()
    )


def stores_for(user):
    if is_platform_admin(user):
        return Store.objects.all()
    if not is_staff_user(user):
        return Store.objects.none()
    return Store.objects.filter(roles__user=user).distinct()


def can_manage_store(user, store):
    if is_platform_admin(user):
        return True
    return user.store_roles.filter(
        store=store, role=StoreRole.Role.STORE_MANAGER
    ).exists()


def can_view_store(user, store):
    return is_platform_admin(user) or user.store_roles.filter(store=store).exists()


def role_names(user):
    return set(user.store_roles.values_list("role", flat=True))


def user_payload(user):
    return {
        "username": user.username,
        "is_platform_admin": is_platform_admin(user),
        "roles": [
            {"role": role.role, "store": role.store.slug if role.store else None}
            for role in user.store_roles.select_related("store")
        ],
        "stores": list(stores_for(user).values_list("slug", flat=True)),
    }


class IsStaff(BasePermission):
    def has_permission(self, request, view):
        return is_staff_user(request.user)


class IsPlatformAdmin(BasePermission):
    def has_permission(self, request, view):
        return is_platform_admin(request.user)
