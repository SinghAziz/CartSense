"""Device token authentication.

Phones authenticate with `X-Device-Token`; staff use the Django session cookie.
"""

from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission

from carts.models import Device

DEVICE_TOKEN_HEADER = "HTTP_X_DEVICE_TOKEN"


class DeviceTokenAuthentication(BaseAuthentication):
    def authenticate(self, request):
        raw_token = request.META.get(DEVICE_TOKEN_HEADER)
        if not raw_token:
            return None
        device = Device.by_token(raw_token)
        if device is None:
            raise AuthenticationFailed("invalid device token")
        return (device, None)


class IsDevice(BasePermission):
    """Only a registered phone may call these endpoints, never a staff session."""

    def has_permission(self, request, view):
        return isinstance(request.user, Device)
