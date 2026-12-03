#!/usr/bin/env python
"""Django management entry point. Run from this directory: ``python manage.py ...``"""

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent
# The perception library lives at the repo root, outside the Django project.
for path in (BACKEND_DIR, REPO_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cartsense.settings")

try:
    from django.core.management import execute_from_command_line
except ImportError as exc:
    raise ImportError(
        "Django is not installed. Activate the virtualenv and install "
        "requirements.txt before running manage.py."
    ) from exc

if __name__ == "__main__":
    execute_from_command_line(sys.argv)
