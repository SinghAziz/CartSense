"""Device and session routes."""

from django.urls import path

from . import views

urlpatterns = [
    path("devices/register", views.register_device, name="device-register"),
    path("sessions", views.start_session, name="session-start"),
    path("sessions/<str:session_id>", views.session_detail, name="session-detail"),
    path("sessions/<str:session_id>/frames", views.submit_frame, name="session-frames"),
    path(
        "sessions/<str:session_id>/manual-events",
        views.manual_event,
        name="session-manual-events",
    ),
    path("sessions/<str:session_id>/close", views.close_session, name="session-close"),
    path(
        "sessions/<str:session_id>/payment",
        views.initiate_payment,
        name="session-payment",
    ),
    path(
        "sessions/<str:session_id>/events", views.session_events, name="session-events"
    ),
    path("stores", views.store_list, name="store-list"),
    path("stores/<slug:slug>/catalogue", views.store_catalogue, name="store-catalogue"),
]
