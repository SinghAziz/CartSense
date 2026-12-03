"""Staff routes for the exception queue."""

from django.urls import path

from . import staff_views

urlpatterns = [
    path("exceptions", staff_views.exception_list, name="staff-exceptions"),
    path(
        "exceptions/<int:pk>/crop.jpg",
        staff_views.exception_crop,
        name="staff-exception-crop",
    ),
    path(
        "exceptions/<int:pk>/resolve",
        staff_views.resolve_exception,
        name="staff-exception-resolve",
    ),
]
