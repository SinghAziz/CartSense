"""URL routing: admin, the JSON API, the built asset bundle, and the app shell."""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

from api.views import spa_index

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("api.urls")),
    # shortcut: Django serves the Vite bundle itself so the demo needs no reverse
    # proxy; put nginx or a CDN in front of /assets/ before any real deployment.
    re_path(
        r"^assets/(?P<path>.*)$",
        serve,
        {"document_root": settings.FRONTEND_DIST / "assets"},
    ),
    # Everything that is not the API, the admin or an asset is the SPA.
    re_path(r"^(?!api/|admin/|assets/).*$", spa_index),
]
