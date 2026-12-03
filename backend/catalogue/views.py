"""Catalogue HTTP endpoints. TODO(ticket 10): scope to the caller's store and role."""

from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from catalogue.models import Store
from catalogue.services import import_products


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def import_catalogue(request):
    """Bulk-add products to one store from a CSV upload."""
    store = Store.objects.filter(slug=request.data.get("store", "")).first()
    if store is None:
        return Response({"detail": "unknown store"}, status=status.HTTP_400_BAD_REQUEST)
    upload = request.FILES.get("file")
    if upload is None:
        return Response(
            {"detail": "file is required"}, status=status.HTTP_400_BAD_REQUEST
        )
    try:
        result = import_products(store, upload)
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return Response(
        {
            "store": store.slug,
            "created": result.created,
            "updated": result.updated,
            "errors": result.errors,
        }
    )
