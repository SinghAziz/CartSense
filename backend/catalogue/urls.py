"""Catalogue routes."""

from django.urls import path

from . import views

urlpatterns = [
    path("products/import", views.import_catalogue, name="catalogue-import"),
    path("products", views.product_collection, name="catalogue-products"),
    path("products/<int:pk>", views.update_product, name="catalogue-update"),
    path("products/<int:pk>/prices", views.price_history, name="catalogue-prices"),
]
