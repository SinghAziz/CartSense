"""Store-scoped dashboard reads."""

from django.urls import path

from . import views

urlpatterns = [
    path("overview", views.overview, name="staff-overview"),
    path("stores", views.store_choices, name="staff-stores"),
    path("products", views.product_list, name="staff-products"),
    path("sessions", views.session_list, name="staff-sessions"),
    path(
        "sessions/<str:session_id>", views.session_review, name="staff-session-review"
    ),
    path("reports/sessions.csv", views.sessions_csv, name="staff-sessions-csv"),
]
