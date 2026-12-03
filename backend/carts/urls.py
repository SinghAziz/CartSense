"""Device and session routes."""

from django.urls import path

from . import views

urlpatterns = [
    path("devices/register", views.register_device, name="device-register"),
    path("sessions", views.start_session, name="session-start"),
    path("sessions/<str:session_id>", views.session_detail, name="session-detail"),
    path("stores/<slug:slug>/catalogue", views.store_catalogue, name="store-catalogue"),
]
