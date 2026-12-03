"""Catalogue routes. Store scoping and role checks land in ticket 10."""

from django.urls import path

from . import views

urlpatterns = [
    path("products/import", views.import_catalogue, name="catalogue-import"),
]
