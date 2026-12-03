"""Health check and the single-page app shell."""

from importlib import import_module
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@permission_classes([AllowAny])
def health(_request):
    """Report liveness, and prove the perception library is importable from Django."""
    try:
        import_module("ml.common")
        perception = "ok"
    except Exception as exc:  # pragma: no cover - only on a broken install
        perception = f"unavailable: {exc}"
    return Response({"status": "ok", "perception": perception})


def spa_index(_request):
    """Serve the built React app. Absent build is an explicit 404, not a blank page."""
    index = Path(settings.FRONTEND_DIST) / "index.html"
    if not index.is_file():
        raise Http404("frontend not built: run `npm run build` in frontend/")
    return FileResponse(index.open("rb"), content_type="text/html")
