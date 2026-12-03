"""API routes."""

from django.urls import include, path

from . import views

urlpatterns = [
    path("health", views.health, name="health"),
    path("staff/", include("catalogue.urls")),
    path("staff/", include("carts.staff_urls")),
    path("", include("carts.urls")),
]
