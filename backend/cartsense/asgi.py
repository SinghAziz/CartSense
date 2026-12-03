"""ASGI entry point. No channels are used: the system is request/response only."""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cartsense.settings")

application = get_asgi_application()
